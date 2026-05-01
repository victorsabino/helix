import { useState } from 'react';
import { getMolSvgUrl } from '../../../api/client';

interface Molecule {
  rank: number;
  name: string;
  smiles: string;
  binding_affinity: number;
  qed_score: number;
  sa_score: number;
  mol_weight?: number;
  logp?: number;
  lipinski_pass?: boolean;
  admet_profile?: Record<string, number>;
  mechanism_hypothesis?: string;
}

interface DiscoveryResultsData {
  type: 'discovery_results';
  gene: string;
  variant: string;
  total: number;
  molecules: Molecule[];
  pipeline_time?: number;
  clinical_significance?: string;
}

function ScoreDots({ value, max = 1 }: { value: number; max?: number }) {
  const pct = Math.min(1, Math.max(0, value / max));
  const color = pct > 0.7 ? 'bg-emerald-500' : pct > 0.4 ? 'bg-amber-500' : 'bg-red-500';
  return (
    <div className="flex items-center gap-1.5">
      <div className="w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct * 100}%` }} />
      </div>
      <span className="text-[10px] font-mono text-gray-500">{value.toFixed(2)}</span>
    </div>
  );
}

function SafetyBadge({ value, label, invert = false }: { value: number; label: string; invert?: boolean }) {
  const isGood = invert ? value < 0.3 : value > 0.7;
  const isBad = invert ? value > 0.6 : value < 0.4;
  const color = isGood ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                isBad ? 'bg-red-50 text-red-700 border-red-200' :
                'bg-amber-50 text-amber-700 border-amber-200';
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded border font-mono ${color}`}>
      {label} {value.toFixed(2)}
    </span>
  );
}

export function DiscoveryResultsBlock({ block }: { block: DiscoveryResultsData }) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [showAll, setShowAll] = useState(false);
  const mols = showAll ? block.molecules : block.molecules.slice(0, 5);

  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm my-3">
      {/* Header */}
      <div className="bg-gradient-to-r from-emerald-50 to-blue-50 px-5 py-4 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
              <span className="text-lg">🧬</span>
              Drug Discovery Results
            </h3>
            <p className="text-xs text-gray-600 mt-0.5">
              <span className="font-mono font-medium">{block.gene}</span> {block.variant}
              {block.clinical_significance && <span className="text-red-600 ml-1">· {block.clinical_significance}</span>}
            </p>
          </div>
          <div className="text-right">
            <p className="text-2xl font-bold text-gray-900">{block.total}</p>
            <p className="text-[10px] text-gray-500 uppercase tracking-wider">candidates</p>
          </div>
        </div>
        {block.pipeline_time && (
          <p className="text-[10px] text-gray-400 mt-2">Generated in {Math.round(block.pipeline_time)}s</p>
        )}
      </div>

      {/* Top candidates */}
      <div className="divide-y divide-gray-100">
        {mols.map((mol) => {
          const isExpanded = expanded === mol.rank;
          const admet = mol.admet_profile || {};
          return (
            <div key={mol.rank}>
              <button
                onClick={() => setExpanded(isExpanded ? null : mol.rank)}
                className="w-full text-left px-5 py-3 hover:bg-gray-50 transition-colors flex items-center gap-4"
              >
                {/* Rank */}
                <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
                  mol.rank === 1 ? 'bg-emerald-100 text-emerald-700' :
                  mol.rank <= 3 ? 'bg-blue-50 text-blue-700' :
                  'bg-gray-100 text-gray-500'
                }`}>
                  {mol.rank}
                </div>

                {/* 2D structure thumbnail */}
                <div className="w-16 h-16 shrink-0 bg-white border border-gray-100 rounded-lg overflow-hidden">
                  <img
                    src={getMolSvgUrl(mol.smiles, 120, 120)}
                    alt={mol.name}
                    className="w-full h-full object-contain"
                    loading="lazy"
                  />
                </div>

                {/* Scores */}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">{mol.name}</p>
                  <div className="flex items-center gap-4 mt-1">
                    <div>
                      <p className="text-[10px] text-gray-400">Binding</p>
                      <p className={`text-sm font-mono font-bold ${
                        mol.binding_affinity < -7 ? 'text-emerald-600' :
                        mol.binding_affinity < -5 ? 'text-amber-600' :
                        'text-red-600'
                      }`}>{mol.binding_affinity.toFixed(1)}</p>
                    </div>
                    <div>
                      <p className="text-[10px] text-gray-400">QED</p>
                      <ScoreDots value={mol.qed_score} />
                    </div>
                    <div>
                      <p className="text-[10px] text-gray-400">SA</p>
                      <p className="text-xs font-mono text-gray-600">{mol.sa_score.toFixed(1)}</p>
                    </div>
                  </div>
                </div>

                {/* Expand chevron */}
                <svg className={`w-4 h-4 text-gray-300 transition-transform shrink-0 ${isExpanded ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
                </svg>
              </button>

              {/* Hypothesis preview (top 3 only, collapsed) */}
              {!isExpanded && mol.mechanism_hypothesis && mol.rank <= 3 && (
                <div className="px-5 pb-2 -mt-1">
                  <p className="text-[11px] text-gray-500 italic leading-relaxed line-clamp-2 pl-11">
                    {mol.mechanism_hypothesis}
                  </p>
                </div>
              )}

              {/* Expanded detail */}
              {isExpanded && (
                <div className="px-5 pb-4 pt-1 bg-gray-50 border-t border-gray-100">
                  <div className="flex gap-4">
                    {/* Larger structure */}
                    <div className="w-40 h-40 bg-white border border-gray-200 rounded-xl overflow-hidden shrink-0">
                      <img src={getMolSvgUrl(mol.smiles, 300, 300)} alt={mol.name} className="w-full h-full object-contain" />
                    </div>

                    <div className="flex-1 space-y-3">
                      {/* SMILES */}
                      <div>
                        <p className="text-[10px] text-gray-400 uppercase tracking-wider mb-0.5">SMILES</p>
                        <div className="flex items-center gap-2">
                          <code className="text-[11px] font-mono text-gray-600 bg-white border border-gray-200 rounded px-2 py-1 block truncate flex-1">
                            {mol.smiles}
                          </code>
                          <button
                            onClick={() => navigator.clipboard.writeText(mol.smiles)}
                            className="text-[10px] text-gray-400 hover:text-emerald-600 shrink-0"
                          >
                            Copy
                          </button>
                        </div>
                      </div>

                      {/* Properties */}
                      <div className="grid grid-cols-4 gap-2">
                        <div>
                          <p className="text-[10px] text-gray-400">MW</p>
                          <p className="text-xs font-mono">{mol.mol_weight?.toFixed(0) || '?'}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-400">LogP</p>
                          <p className="text-xs font-mono">{mol.logp?.toFixed(1) || '?'}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-400">Lipinski</p>
                          <p className={`text-xs font-mono ${mol.lipinski_pass ? 'text-emerald-600' : 'text-red-600'}`}>
                            {mol.lipinski_pass ? 'PASS' : 'FAIL'}
                          </p>
                        </div>
                        <div>
                          <p className="text-[10px] text-gray-400">Binding</p>
                          <p className="text-xs font-mono font-bold">{mol.binding_affinity.toFixed(2)} kcal/mol</p>
                        </div>
                      </div>

                      {/* ADMET */}
                      {Object.keys(admet).length > 0 && (
                        <div>
                          <p className="text-[10px] text-gray-400 uppercase tracking-wider mb-1">Safety</p>
                          <div className="flex flex-wrap gap-1">
                            {admet.herg_inhibitor != null && <SafetyBadge value={admet.herg_inhibitor} label="hERG" invert />}
                            {admet.ames_mutagenicity != null && <SafetyBadge value={admet.ames_mutagenicity} label="AMES" invert />}
                            {admet.dili_risk != null && <SafetyBadge value={admet.dili_risk} label="DILI" invert />}
                            {admet.bioavailability != null && <SafetyBadge value={admet.bioavailability} label="BioAv" />}
                            {admet.bbb_penetration != null && <SafetyBadge value={admet.bbb_penetration} label="BBB" />}
                          </div>
                        </div>
                      )}

                      {/* Mechanism hypothesis */}
                      {mol.mechanism_hypothesis && (
                        <div className="bg-white border border-emerald-100 rounded-lg p-3">
                          <p className="text-[10px] text-emerald-600 uppercase tracking-wider font-medium mb-1">💡 Mechanism Hypothesis</p>
                          <p className="text-xs text-gray-700 leading-relaxed">{mol.mechanism_hypothesis}</p>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Show more / View full */}
      <div className="px-5 py-3 border-t border-gray-100 flex items-center justify-between">
        {block.molecules.length > 5 && (
          <button
            onClick={() => setShowAll(!showAll)}
            className="text-xs text-emerald-600 hover:text-emerald-700 font-medium"
          >
            {showAll ? 'Show top 5' : `Show all ${block.total} candidates`}
          </button>
        )}
        <div className="flex gap-2 ml-auto">
          <button
            onClick={() => {
              const csv = ['Rank,Name,SMILES,Vina,QED,SA,MW', ...block.molecules.map(m =>
                `${m.rank},"${m.name}","${m.smiles}",${m.binding_affinity},${m.qed_score},${m.sa_score},${m.mol_weight||''}`
              )].join('\n');
              const blob = new Blob([csv], { type: 'text/csv' });
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url; a.download = `${block.gene}_candidates.csv`; a.click();
              URL.revokeObjectURL(url);
            }}
            className="text-[10px] px-2 py-1 bg-gray-100 hover:bg-gray-200 text-gray-600 rounded transition-colors"
          >
            Export CSV
          </button>
        </div>
      </div>
    </div>
  );
}
