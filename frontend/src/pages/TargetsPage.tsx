import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { listPipelineJobs, chatGenes } from '../api/client';
import type { Molecule } from '../types';

interface AnalyzedTarget {
  gene: string;
  runs: Array<{ runId: string; variant: string; date: string; moleculeCount: number }>;
  totalMolecules: number;
  bestAffinity: number | null;
}

type TabKey = 'analyzed' | 'cpic' | 'all';

export function TargetsPage() {
  const navigate = useNavigate();
  const [analyzedTargets, setAnalyzedTargets] = useState<AnalyzedTarget[]>([]);
  const [cpicGenes, setCpicGenes] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [tab, setTab] = useState<TabKey>('analyzed');

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const [jobs, genesResp] = await Promise.all([listPipelineJobs(), chatGenes()]);

        // Build analyzed targets map
        const completed = jobs.filter((j: any) => j.status === 'completed');
        const targetMap = new Map<string, AnalyzedTarget>();

        for (const j of completed) {
          const mols: Molecule[] = j.results ?? [];
          const runId = j.id ?? j.job_id;
          const existing = targetMap.get(j.gene);
          const entry: AnalyzedTarget = existing ?? {
            gene: j.gene,
            runs: [],
            totalMolecules: 0,
            bestAffinity: null,
          };
          entry.runs.push({
            runId,
            variant: j.variant,
            date: j.created_at,
            moleculeCount: mols.length,
          });
          entry.totalMolecules += mols.length;
          const best = mols.length ? Math.min(...mols.map((m: any) => m.binding_affinity)) : null;
          if (best !== null && (entry.bestAffinity === null || best < entry.bestAffinity)) {
            entry.bestAffinity = best;
          }
          targetMap.set(j.gene, entry);
        }

        setAnalyzedTargets(
          [...targetMap.values()].sort((a, b) => (a.bestAffinity ?? 0) - (b.bestAffinity ?? 0))
        );
        setCpicGenes((genesResp as any).genes ?? genesResp ?? []);
      } catch {
        // best-effort
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const analyzedGenes = useMemo(() => new Set(analyzedTargets.map((t) => t.gene)), [analyzedTargets]);

  const filteredAnalyzed = useMemo(() => {
    if (!search) return analyzedTargets;
    const q = search.toLowerCase();
    return analyzedTargets.filter((t) => t.gene.toLowerCase().includes(q));
  }, [analyzedTargets, search]);

  const filteredCPIC = useMemo(() => {
    if (!search) return cpicGenes;
    const q = search.toLowerCase();
    return cpicGenes.filter((g) => g.toLowerCase().includes(q));
  }, [cpicGenes, search]);

  const allGenes = useMemo(() => {
    const s = new Set([...analyzedTargets.map((t) => t.gene), ...cpicGenes]);
    const arr = [...s].sort();
    if (!search) return arr;
    const q = search.toLowerCase();
    return arr.filter((g) => g.toLowerCase().includes(q));
  }, [analyzedTargets, cpicGenes, search]);

  function formatDate(iso: string) {
    return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }

  const tabs: { key: TabKey; label: string; count: number }[] = [
    { key: 'analyzed', label: 'Analyzed', count: analyzedTargets.length },
    { key: 'cpic', label: 'CPIC Pharmacogenes', count: cpicGenes.length },
    { key: 'all', label: 'All', count: new Set([...analyzedTargets.map((t) => t.gene), ...cpicGenes]).size },
  ];

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-gray-900">Targets</h1>
        <p className="text-sm text-gray-500 mt-0.5">Protein targets from analyses + CPIC pharmacogenes</p>
      </div>

      {/* Search */}
      <div className="relative">
        <svg className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
        </svg>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search genes…"
          className="w-full bg-white border border-gray-300 rounded-lg pl-10 pr-4 py-2.5 text-sm text-gray-900 placeholder-gray-400 font-mono focus:outline-none focus:border-gray-400 transition"
        />
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 border-b border-gray-200">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px ${
              tab === t.key
                ? 'border-emerald-500 text-gray-900'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            {t.label}
            <span className="ml-1.5 text-xs text-gray-400">{loading ? '…' : t.count}</span>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="border border-gray-200 rounded-xl p-12 flex items-center justify-center bg-white">
          <div className="flex items-center gap-3 text-gray-500">
            <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm">Loading targets…</span>
          </div>
        </div>
      ) : (
        <>
          {(tab === 'analyzed' || tab === 'all') && (
            <section className="flex flex-col gap-3">
              {tab === 'all' && (
                <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider">Analyzed Targets</h2>
              )}
              {filteredAnalyzed.length === 0 ? (
                <div className="border border-gray-200 rounded-xl p-8 text-center text-gray-400 text-sm bg-white">
                  {analyzedTargets.length === 0
                    ? 'No completed pipeline runs yet. Run an analysis first.'
                    : 'No analyzed targets match your search.'}
                </div>
              ) : (
                <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
                  {filteredAnalyzed.map((target, i) => (
                    <div
                      key={target.gene}
                      className={`px-5 py-4 flex items-center gap-4 hover:bg-gray-50 transition-colors ${
                        i < filteredAnalyzed.length - 1 ? 'border-b border-gray-200' : ''
                      }`}
                    >
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-3">
                          <span className="font-mono font-semibold text-gray-900">{target.gene}</span>
                          <span className="text-xs text-gray-400 font-mono">
                            {target.runs.length} {target.runs.length === 1 ? 'run' : 'runs'}
                          </span>
                          <span className="text-xs text-gray-400 font-mono">{target.totalMolecules} molecules</span>
                          {target.bestAffinity !== null && (
                            <span className="text-xs text-amber-400 font-mono">
                              Best {target.bestAffinity.toFixed(2)} kcal/mol
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap gap-2 mt-1.5">
                          {target.runs.map((r) => (
                            <button
                              key={r.runId}
                              onClick={() => navigate(`/analysis/${r.runId}`)}
                              className="text-xs font-mono px-2 py-0.5 rounded bg-gray-100 text-gray-500 hover:text-gray-900 hover:bg-gray-200 transition-colors border border-gray-200"
                            >
                              {r.variant} · {formatDate(r.date)}
                            </button>
                          ))}
                        </div>
                      </div>
                      <button
                        onClick={() => navigate(`/analysis/${target.runs[0].runId}`)}
                        className="shrink-0 text-xs text-emerald-500 hover:text-emerald-400 transition-colors font-medium"
                      >
                        View Analysis →
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {(tab === 'cpic' || tab === 'all') && (
            <section className="flex flex-col gap-3">
              {tab === 'all' && (
                <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mt-2">
                  CPIC Pharmacogenes ({cpicGenes.length})
                </h2>
              )}
              {filteredCPIC.length === 0 ? (
                <div className="border border-gray-200 rounded-xl p-8 text-center text-gray-400 text-sm bg-white">
                  No CPIC genes match your search.
                </div>
              ) : (
                <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 divide-x-0 divide-y divide-gray-100">
                    {filteredCPIC.map((gene) => {
                      const isAnalyzed = analyzedGenes.has(gene);
                      return (
                        <div
                          key={gene}
                          className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-gray-50 transition-colors border-b border-gray-100 last:border-b-0"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="font-mono text-sm text-gray-900 truncate">{gene}</span>
                            {isAnalyzed && (
                              <span className="inline-flex shrink-0 items-center px-1.5 py-0.5 rounded text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                                analyzed
                              </span>
                            )}
                          </div>
                          <button
                            onClick={() => navigate(`/targets/${encodeURIComponent(gene)}`)}
                            className="shrink-0 text-xs text-blue-400 hover:text-blue-300 transition-colors font-medium whitespace-nowrap"
                          >
                            View target →
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </section>
          )}

          {tab === 'all' && (
            <section className="flex flex-col gap-3">
              <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mt-2">All Unique Genes</h2>
              <div className="border border-gray-200 rounded-xl p-4 bg-white shadow-sm">
                <div className="flex flex-wrap gap-2">
                  {allGenes.map((gene) => {
                    const isAnalyzed = analyzedGenes.has(gene);
                    return (
                      <button
                        key={gene}
                        onClick={() => navigate(`/targets/${encodeURIComponent(gene)}`)}
                        className={`px-2.5 py-1 rounded text-xs font-mono transition-colors ${
                          isAnalyzed
                            ? 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-200'
                            : 'bg-gray-100 text-gray-500 hover:bg-gray-200 hover:text-gray-700 border border-gray-200'
                        }`}
                      >
                        {gene}
                      </button>
                    );
                  })}
                </div>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
