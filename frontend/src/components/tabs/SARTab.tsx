import { useState, useMemo } from 'react';
import type { Molecule } from '../../types';
import { getMolSvgUrl } from '../../api/client';

interface Props {
  molecules: Molecule[];
}

type SortKey = 'rank' | 'binding_affinity' | 'qed_score' | 'sa_score' | 'mol_weight' | 'logp' | 'tpsa' | 'composite_score';
type SortDir = 'asc' | 'desc';

const COLUMNS: { key: SortKey; label: string; unit?: string; decimals?: number; good?: 'low' | 'high' }[] = [
  { key: 'rank', label: '#', good: 'low' },
  { key: 'composite_score', label: 'Score', decimals: 3, good: 'high' },
  { key: 'binding_affinity', label: 'Vina', unit: 'kcal/mol', decimals: 2, good: 'low' },
  { key: 'qed_score', label: 'QED', decimals: 3, good: 'high' },
  { key: 'sa_score', label: 'SA', decimals: 1, good: 'low' },
  { key: 'mol_weight', label: 'MW', unit: 'Da', decimals: 0, good: 'low' },
  { key: 'logp', label: 'LogP', decimals: 2 },
  { key: 'tpsa', label: 'TPSA', decimals: 0 },
];

function colorScale(value: number, min: number, max: number, good: 'low' | 'high' | undefined): string {
  if (min === max) return '';
  const norm = (value - min) / (max - min); // 0 = min, 1 = max
  const t = good === 'low' ? 1 - norm : good === 'high' ? norm : 0.5;
  if (t > 0.7) return 'bg-blue-50 text-blue-800';
  if (t > 0.4) return 'bg-amber-50 text-amber-800';
  if (t < 0.3 && good) return 'bg-orange-50 text-orange-800';
  return '';
}

function CompareArrow({ a, b, good }: { a: number; b: number; good?: 'low' | 'high' }) {
  if (a === b) return null;
  const better = good === 'low' ? b < a : good === 'high' ? b > a : null;
  if (better === null) return null;
  return (
    <span className={`text-xs ml-1 ${better ? 'text-blue-500' : 'text-orange-500'}`}>
      {better ? '\u2191' : '\u2193'}
    </span>
  );
}

export function SARTab({ molecules }: Props) {
  const [sortKey, setSortKey] = useState<SortKey>('rank');
  const [sortDir, setSortDir] = useState<SortDir>('asc');
  const [compareIdx, setCompareIdx] = useState<[number, number] | null>(null);
  const [showStructures, setShowStructures] = useState(true);

  // Compute column min/max for color scaling
  const ranges = useMemo(() => {
    const r: Record<string, { min: number; max: number }> = {};
    for (const col of COLUMNS) {
      const vals = molecules.map((m) => (m as any)[col.key]).filter((v) => v != null && !isNaN(v));
      r[col.key] = { min: Math.min(...vals), max: Math.max(...vals) };
    }
    return r;
  }, [molecules]);

  const sorted = useMemo(() => {
    return [...molecules].sort((a, b) => {
      const va = (a as any)[sortKey] ?? 0;
      const vb = (b as any)[sortKey] ?? 0;
      return sortDir === 'asc' ? va - vb : vb - va;
    });
  }, [molecules, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortKey(key); setSortDir(key === 'qed_score' || key === 'composite_score' ? 'desc' : 'asc'); }
  }

  const admetKeys = ['herg_inhibitor', 'ames_mutagenicity', 'dili_risk', 'bioavailability', 'bbb_penetration', 'cyp3a4_inhibitor'];
  const admetLabels: Record<string, string> = {
    herg_inhibitor: 'hERG', ames_mutagenicity: 'AMES', dili_risk: 'DILI',
    bioavailability: 'BioAv', bbb_penetration: 'BBB', cyp3a4_inhibitor: 'CYP3A4',
  };

  return (
    <div className="flex flex-col gap-4 py-6">
      {/* Controls */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-gray-700">Structure-Activity Relationship</h2>
          <span className="text-xs text-gray-400 font-mono">{molecules.length} molecules</span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowStructures((v) => !v)}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono border transition-colors ${
              showStructures ? 'bg-gray-100 border-gray-300 text-gray-700' : 'border-gray-200 text-gray-400'
            }`}
          >
            {showStructures ? 'Hide structures' : 'Show structures'}
          </button>
          {compareIdx && (
            <button onClick={() => setCompareIdx(null)} className="px-3 py-1.5 rounded-lg text-xs font-mono border border-red-200 text-red-500">
              Clear compare
            </button>
          )}
        </div>
      </div>

      {/* SAR Table */}
      <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50">
                {showStructures && <th className="px-2 py-2 text-left text-gray-500 font-medium uppercase tracking-wider w-20">Struct</th>}
                <th className="px-2 py-2 text-left text-gray-500 font-medium uppercase tracking-wider">Name</th>
                {COLUMNS.map((col) => (
                  <th
                    key={col.key}
                    onClick={() => toggleSort(col.key)}
                    className="px-2 py-2 text-right text-gray-500 font-medium uppercase tracking-wider cursor-pointer hover:text-gray-700 select-none whitespace-nowrap"
                  >
                    {col.label}
                    {sortKey === col.key && <span className="text-blue-500 ml-0.5">{sortDir === 'asc' ? '\u2191' : '\u2193'}</span>}
                  </th>
                ))}
                <th className="px-2 py-2 text-center text-gray-500 font-medium uppercase tracking-wider">Lip</th>
                {admetKeys.map((k) => (
                  <th key={k} className="px-2 py-2 text-right text-gray-500 font-medium uppercase tracking-wider whitespace-nowrap">
                    {admetLabels[k]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((mol, i) => {
                const isCompareA = compareIdx?.[0] === i;
                const isCompareB = compareIdx?.[1] === i;
                const highlight = isCompareA ? 'bg-blue-50' : isCompareB ? 'bg-purple-50' : i % 2 === 0 ? 'bg-white' : 'bg-gray-50/50';
                const compareRef = compareIdx ? sorted[compareIdx[0]] : null;

                return (
                  <tr
                    key={mol.id || mol.smiles}
                    className={`border-b border-gray-100 last:border-0 hover:bg-gray-100 transition-colors cursor-pointer ${highlight}`}
                    onClick={() => {
                      if (!compareIdx) setCompareIdx([i, -1]);
                      else if (compareIdx[1] === -1 && compareIdx[0] !== i) setCompareIdx([compareIdx[0], i]);
                      else setCompareIdx([i, -1]);
                    }}
                  >
                    {showStructures && (
                      <td className="px-2 py-1">
                        <img src={getMolSvgUrl(mol.smiles, 80, 80)} alt="" className="w-20 h-20 object-contain" loading="lazy" />
                      </td>
                    )}
                    <td className="px-2 py-2 font-mono text-gray-900 whitespace-nowrap">{mol.name}</td>
                    {COLUMNS.map((col) => {
                      const val = (mol as any)[col.key];
                      const display = val != null ? (col.decimals != null ? Number(val).toFixed(col.decimals) : val) : '-';
                      const bg = val != null ? colorScale(val, ranges[col.key]?.min ?? 0, ranges[col.key]?.max ?? 1, col.good) : '';
                      return (
                        <td key={col.key} className={`px-2 py-2 text-right font-mono whitespace-nowrap ${bg}`}>
                          {display}
                          {compareRef && isCompareB && val != null && (compareRef as any)[col.key] != null && (
                            <CompareArrow a={(compareRef as any)[col.key]} b={val} good={col.good} />
                          )}
                        </td>
                      );
                    })}
                    <td className={`px-2 py-2 text-center font-mono ${mol.lipinski_pass ? 'text-blue-600' : 'text-orange-500'}`}>
                      {mol.lipinski_pass ? 'P' : 'F'}
                    </td>
                    {admetKeys.map((k) => {
                      const val = mol.admet_profile?.[k as keyof typeof mol.admet_profile] as number | undefined;
                      const isDanger = k !== 'bioavailability' && k !== 'bbb_penetration' ? (val ?? 0) > 0.5 : false;
                      const isGood = k === 'bioavailability' ? (val ?? 0) > 0.5 : false;
                      return (
                        <td key={k} className={`px-2 py-2 text-right font-mono whitespace-nowrap ${isDanger ? 'text-orange-600 bg-orange-50' : isGood ? 'text-blue-600 bg-blue-50' : 'text-gray-500'}`}>
                          {val != null ? val.toFixed(2) : '-'}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Compare panel */}
      {compareIdx && compareIdx[1] >= 0 && (
        <ComparePanel a={sorted[compareIdx[0]]} b={sorted[compareIdx[1]]} columns={COLUMNS} admetKeys={admetKeys} admetLabels={admetLabels} />
      )}

      <div className="flex items-center gap-4 text-xs text-gray-400 flex-wrap">
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-blue-50 border border-blue-200 inline-block" /> Favorable</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-amber-50 border border-amber-200 inline-block" /> Moderate</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-orange-50 border border-orange-200 inline-block" /> Unfavorable</span>
        <span className="ml-auto">Click two rows to compare</span>
      </div>
    </div>
  );
}

function ComparePanel({ a, b, columns, admetKeys, admetLabels }: {
  a: Molecule; b: Molecule;
  columns: typeof COLUMNS;
  admetKeys: string[];
  admetLabels: Record<string, string>;
}) {
  return (
    <div className="border border-gray-200 rounded-xl bg-white p-5 shadow-sm">
      <h3 className="text-sm font-semibold text-gray-700 mb-4">Molecule Comparison</h3>
      <div className="grid grid-cols-2 gap-6">
        {/* Structures */}
        <div className="flex flex-col items-center gap-2">
          <img src={getMolSvgUrl(a.smiles)} alt="" className="w-40 h-40 object-contain" />
          <span className="text-xs font-mono font-medium text-blue-700">{a.name}</span>
        </div>
        <div className="flex flex-col items-center gap-2">
          <img src={getMolSvgUrl(b.smiles)} alt="" className="w-40 h-40 object-contain" />
          <span className="text-xs font-mono font-medium text-purple-700">{b.name}</span>
        </div>
      </div>

      {/* Property diff table */}
      <table className="w-full text-xs mt-4">
        <thead>
          <tr className="border-b border-gray-200">
            <th className="text-left py-1.5 text-gray-500 font-medium">Property</th>
            <th className="text-right py-1.5 text-blue-600 font-medium">{a.name}</th>
            <th className="text-right py-1.5 text-purple-600 font-medium">{b.name}</th>
            <th className="text-right py-1.5 text-gray-500 font-medium">Delta</th>
          </tr>
        </thead>
        <tbody>
          {columns.map((col) => {
            const va = (a as any)[col.key] ?? 0;
            const vb = (b as any)[col.key] ?? 0;
            const delta = vb - va;
            const better = col.good === 'low' ? delta < 0 : col.good === 'high' ? delta > 0 : null;
            return (
              <tr key={col.key} className="border-b border-gray-50">
                <td className="py-1.5 text-gray-600 font-mono">{col.label} {col.unit ? `(${col.unit})` : ''}</td>
                <td className="py-1.5 text-right font-mono">{col.decimals != null ? va.toFixed(col.decimals) : va}</td>
                <td className="py-1.5 text-right font-mono">{col.decimals != null ? vb.toFixed(col.decimals) : vb}</td>
                <td className={`py-1.5 text-right font-mono ${better === true ? 'text-blue-600' : better === false ? 'text-orange-600' : 'text-gray-400'}`}>
                  {delta > 0 ? '+' : ''}{col.decimals != null ? delta.toFixed(col.decimals) : delta}
                </td>
              </tr>
            );
          })}
          {admetKeys.map((k) => {
            const va = (a.admet_profile as any)?.[k] ?? 0;
            const vb = (b.admet_profile as any)?.[k] ?? 0;
            const delta = vb - va;
            const isDangerKey = k !== 'bioavailability' && k !== 'bbb_penetration';
            const better = isDangerKey ? delta < 0 : delta > 0;
            return (
              <tr key={k} className="border-b border-gray-50">
                <td className="py-1.5 text-gray-600 font-mono">{admetLabels[k]}</td>
                <td className="py-1.5 text-right font-mono">{va.toFixed(3)}</td>
                <td className="py-1.5 text-right font-mono">{vb.toFixed(3)}</td>
                <td className={`py-1.5 text-right font-mono ${better ? 'text-blue-600' : 'text-orange-600'}`}>
                  {delta > 0 ? '+' : ''}{delta.toFixed(3)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
