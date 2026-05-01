import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { listPipelineJobs, getMolSvgUrl } from '../api/client';
import type { Molecule } from '../types';

interface TaggedMolecule extends Molecule {
  sourceGene: string;
  sourceVariant: string;
  sourceRunId: string;
  sourceDate: string;
}

type SortKey = 'rank' | 'binding_affinity' | 'qed_score' | 'mol_weight';
type SortDir = 'asc' | 'desc';

function safetyLabel(m: Molecule): { text: string; icon: string; color: string } {
  if (!m.admet_profile) return { text: 'N/A', icon: '—', color: 'text-gray-500' };
  const concern = m.admet_profile.herg_inhibitor > 0.5 || m.admet_profile.ames_mutagenicity > 0.5;
  if (concern) return { text: 'Review', icon: '⚠', color: 'text-amber-400' };
  return { text: 'Safe', icon: '✓', color: 'text-emerald-400' };
}

function exportCSV(molecules: TaggedMolecule[]) {
  const headers = ['Name', 'Target', 'Vina (kcal/mol)', 'QED', 'MW', 'LogP', 'Lipinski', 'hERG', 'AMES', 'Bioavailability', 'SMILES', 'Source Run'];
  const rows = molecules.map((m) => [
    m.name,
    m.sourceGene,
    m.binding_affinity.toFixed(2),
    m.qed_score.toFixed(3),
    m.mol_weight.toFixed(1),
    m.logp.toFixed(2),
    m.lipinski_pass ? 'PASS' : 'FAIL',
    m.admet_profile?.herg_inhibitor?.toFixed(3) ?? '',
    m.admet_profile?.ames_mutagenicity?.toFixed(3) ?? '',
    m.admet_profile?.bioavailability?.toFixed(3) ?? '',
    m.smiles,
    `${m.sourceGene} ${m.sourceVariant}`,
  ]);
  const csv = [headers, ...rows].map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'molecules.csv';
  a.click();
  URL.revokeObjectURL(url);
}

export function MoleculesPage() {
  const navigate = useNavigate();
  const [molecules, setMolecules] = useState<TaggedMolecule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [safeOnly, setSafeOnly] = useState(false);
  const [minQED, setMinQED] = useState(0);
  const [selected, setSelected] = useState<TaggedMolecule | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>('binding_affinity');
  const [sortDir, setSortDir] = useState<SortDir>('asc');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const jobs = await listPipelineJobs();
        const completed = jobs.filter((j: any) => j.status === 'completed');
        const all: TaggedMolecule[] = [];
        for (const j of completed) {
          const mols = (j.results ?? []) as Molecule[];
          for (const m of mols) {
            all.push({
              ...m,
              sourceGene: j.gene,
              sourceVariant: j.variant,
              sourceRunId: j.id ?? j.job_id,
              sourceDate: j.created_at,
            });
          }
        }
        setMolecules(all);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load molecules');
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const filtered = useMemo(() => {
    let list = molecules;
    if (search) {
      const q = search.toLowerCase();
      list = list.filter(
        (m) =>
          m.name.toLowerCase().includes(q) ||
          m.smiles.toLowerCase().includes(q) ||
          m.sourceGene.toLowerCase().includes(q) ||
          m.sourceVariant.toLowerCase().includes(q)
      );
    }
    if (safeOnly) {
      list = list.filter((m) => {
        if (!m.admet_profile) return false;
        return m.admet_profile.herg_inhibitor <= 0.5 && m.admet_profile.ames_mutagenicity <= 0.5;
      });
    }
    if (minQED > 0) {
      list = list.filter((m) => m.qed_score >= minQED);
    }
    list = [...list].sort((a, b) => {
      const v = (m: TaggedMolecule) => {
        if (sortKey === 'rank') return m.rank;
        if (sortKey === 'binding_affinity') return m.binding_affinity;
        if (sortKey === 'qed_score') return m.qed_score;
        return m.mol_weight;
      };
      return sortDir === 'asc' ? v(a) - v(b) : v(b) - v(a);
    });
    return list;
  }, [molecules, search, safeOnly, minQED, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'binding_affinity' ? 'asc' : 'desc');
    }
  }

  function SortArrow({ col }: { col: SortKey }) {
    if (sortKey !== col) return <span className="text-gray-700 ml-1">↕</span>;
    return <span className="text-emerald-400 ml-1">{sortDir === 'asc' ? '↑' : '↓'}</span>;
  }

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-gray-900">Molecule Library</h1>
          <p className="text-sm text-gray-500 mt-0.5">Loading molecules from all pipeline runs…</p>
        </div>
        <div className="border border-gray-200 rounded-xl p-12 flex items-center justify-center bg-white">
          <div className="flex items-center gap-3 text-gray-500">
            <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm">Aggregating runs…</span>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold tracking-tight text-gray-900">Molecule Library</h1>
        <div className="border border-red-200 bg-red-50 rounded-xl p-8 text-center text-red-600 text-sm">{error}</div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-gray-900">Molecule Library</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            {filtered.length === molecules.length
              ? `${molecules.length} candidate molecules from ${new Set(molecules.map((m) => m.sourceRunId)).size} pipeline runs`
              : `Showing ${filtered.length} of ${molecules.length} molecules`}
          </p>
        </div>
        <button
          onClick={() => exportCSV(filtered)}
          disabled={filtered.length === 0}
          className="flex items-center gap-2 px-4 py-2 bg-white border border-gray-300 hover:bg-gray-50 text-gray-700 rounded-lg text-sm font-medium transition-colors disabled:opacity-40"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
          </svg>
          Export CSV
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <svg className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
          </svg>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, SMILES, or target…"
            className="w-full bg-white border border-gray-300 rounded-lg pl-10 pr-4 py-2.5 text-sm text-gray-900 placeholder-gray-400 font-mono focus:outline-none focus:border-gray-400 transition"
          />
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => setSafeOnly((v) => !v)}
            className={`px-3 py-2 rounded-lg text-xs font-medium border transition-colors ${
              safeOnly ? 'bg-emerald-50 border-emerald-400 text-emerald-700' : 'border-gray-200 text-gray-500 hover:border-gray-300 hover:text-gray-700'
            }`}
          >
            Safe only
          </button>
          <button
            onClick={() => setMinQED((v) => (v === 0 ? 0.5 : v === 0.5 ? 0.7 : 0))}
            className={`px-3 py-2 rounded-lg text-xs font-medium border transition-colors ${
              minQED > 0 ? 'bg-blue-50 border-blue-400 text-blue-700' : 'border-gray-200 text-gray-500 hover:border-gray-300 hover:text-gray-700'
            }`}
          >
            {minQED === 0 ? 'Any QED' : minQED === 0.5 ? 'QED > 0.5' : 'QED > 0.7'}
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="border border-gray-200 rounded-xl p-12 text-center text-gray-400 text-sm bg-white">
          {molecules.length === 0 ? 'No completed pipeline runs found. Run a new analysis first.' : `No molecules match your filters.`}
        </div>
      ) : (
        <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50">
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider">#</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider w-16">Struct</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider">Name</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider">Target</th>
                  <th
                    className="text-right px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer select-none hover:text-gray-700"
                    onClick={() => toggleSort('binding_affinity')}
                  >
                    Vina <SortArrow col="binding_affinity" />
                  </th>
                  <th
                    className="text-right px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer select-none hover:text-gray-700"
                    onClick={() => toggleSort('qed_score')}
                  >
                    QED <SortArrow col="qed_score" />
                  </th>
                  <th
                    className="text-right px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer select-none hover:text-gray-700"
                    onClick={() => toggleSort('mol_weight')}
                  >
                    MW <SortArrow col="mol_weight" />
                  </th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider">Safety</th>
                  <th className="text-left px-4 py-3 text-xs font-medium text-gray-500 uppercase tracking-wider">Lipinski</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((m, i) => {
                  const safety = safetyLabel(m);
                  const isSelected = selected?.name === m.name && selected?.sourceRunId === m.sourceRunId;
                  return (
                    <tr
                      key={`${m.sourceRunId}-${m.name}-${i}`}
                      onClick={() => setSelected(isSelected ? null : m)}
                      className={`border-b border-gray-100 last:border-0 cursor-pointer transition-colors ${
                        isSelected ? 'bg-emerald-50' : 'hover:bg-gray-50'
                      }`}
                    >
                      <td className="px-4 py-3 text-gray-400 font-mono text-xs">{i + 1}</td>
                      <td className="px-2 py-1">
                        <img src={getMolSvgUrl(m.smiles, 64, 64)} alt="" className="w-14 h-14 object-contain" loading="lazy" />
                      </td>
                      <td className="px-4 py-3 font-mono text-gray-900 text-xs">{m.name}</td>
                      <td className="px-4 py-3">
                        <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200 font-mono">
                          {m.sourceGene}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs text-amber-300">{m.binding_affinity.toFixed(2)}</td>
                      <td className="px-4 py-3 text-right font-mono text-xs text-gray-900">{m.qed_score.toFixed(3)}</td>
                      <td className="px-4 py-3 text-right font-mono text-xs text-gray-500">{m.mol_weight.toFixed(1)}</td>
                      <td className={`px-4 py-3 text-xs font-medium ${safety.color}`}>{safety.icon} {safety.text}</td>
                      <td className={`px-4 py-3 text-xs font-medium ${m.lipinski_pass ? 'text-emerald-400' : 'text-red-400'}`}>
                        {m.lipinski_pass ? 'PASS' : 'FAIL'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Detail panel */}
      {selected && (
        <div className="border border-gray-200 rounded-xl bg-white p-5 flex flex-col gap-4 shadow-sm">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="font-mono font-semibold text-gray-900 text-base">{selected.name}</h2>
              <p className="text-xs text-gray-500 mt-0.5">
                Source: {selected.sourceGene} {selected.sourceVariant} —{' '}
                {new Date(selected.sourceDate).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
              </p>
            </div>
            <button
              onClick={() => setSelected(null)}
              className="text-gray-600 hover:text-gray-400 text-lg leading-none"
            >
              ×
            </button>
          </div>

          {/* SMILES */}
          <div className="bg-gray-50 border border-gray-200 rounded-lg px-4 py-3 font-mono text-xs text-gray-700 break-all flex items-start gap-3">
            <span className="text-gray-400 shrink-0 mt-0.5">SMILES</span>
            <span className="flex-1">{selected.smiles}</span>
            <button
              onClick={() => {
                navigator.clipboard.writeText(selected.smiles);
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              }}
              className="shrink-0 text-gray-400 hover:text-gray-700 text-xs transition-colors"
            >
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>

          {/* Properties grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'MW', value: `${selected.mol_weight.toFixed(1)} Da` },
              { label: 'LogP', value: selected.logp.toFixed(2) },
              { label: 'SA Score', value: selected.sa_score.toFixed(2) },
              { label: 'TPSA', value: selected.tpsa != null ? `${selected.tpsa.toFixed(1)} Å²` : 'N/A' },
              { label: 'Vina', value: `${selected.binding_affinity.toFixed(2)} kcal/mol` },
              { label: 'QED', value: selected.qed_score.toFixed(3) },
              { label: 'Lipinski', value: selected.lipinski_pass ? 'PASS' : 'FAIL' },
              { label: 'HBD / HBA', value: `${selected.hbd} / ${selected.hba}` },
            ].map(({ label, value }) => (
              <div key={label} className="bg-gray-50 border border-gray-200 rounded-lg px-3 py-2.5">
                <p className="text-xs text-gray-400 font-medium">{label}</p>
                <p className="text-sm font-mono text-gray-900 mt-0.5">{value}</p>
              </div>
            ))}
          </div>

          {/* ADMET */}
          {selected.admet_profile && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {[
                { label: 'hERG', value: selected.admet_profile.herg_inhibitor, danger: selected.admet_profile.herg_inhibitor > 0.5 },
                { label: 'AMES', value: selected.admet_profile.ames_mutagenicity, danger: selected.admet_profile.ames_mutagenicity > 0.5 },
                { label: 'Bioavailability', value: selected.admet_profile.bioavailability, danger: false },
                { label: 'BBB', value: selected.admet_profile.bbb_penetration, danger: false },
                { label: 'CYP3A4 Inhib', value: selected.admet_profile.cyp3a4_inhibitor, danger: selected.admet_profile.cyp3a4_inhibitor > 0.5 },
                { label: 'DILI Risk', value: selected.admet_profile.dili_risk, danger: selected.admet_profile.dili_risk > 0.5 },
              ].map(({ label, value, danger }) => (
                <div key={label} className="bg-gray-50 border border-gray-200 rounded-lg px-3 py-2.5">
                  <p className="text-xs text-gray-400 font-medium">{label}</p>
                  <p className={`text-sm font-mono mt-0.5 ${danger ? 'text-amber-400' : 'text-emerald-400'}`}>
                    {value.toFixed(3)}
                  </p>
                </div>
              ))}
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center gap-3 pt-1">
            <button
              onClick={() => navigate(`/analysis/${selected.sourceRunId}`)}
              className="px-4 py-2 bg-emerald-700 hover:bg-emerald-600 text-white rounded-lg text-xs font-medium transition-colors"
            >
              View in Analysis →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
