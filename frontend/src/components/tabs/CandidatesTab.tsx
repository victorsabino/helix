import { useState } from 'react';
import type { Molecule } from '../../types';
import { MoleculeTable } from '../MoleculeTable';
import { ScoreRadar } from '../ScoreRadar';
import { ADMETPanel } from '../ADMETPanel';
import { ExportButtons } from '../ExportButtons';
import { ADMETRadar } from '../ADMETRadar';
import { Badge } from '../ui/Badge';
import { SafetyHeatmap } from '../research/SafetyHeatmap';
import { ExportPanel } from '../research/ExportPanel';
import { MoleculeView } from '../research/MoleculeView';

interface Props {
  molecules: Molecule[];
  jobId: string;
}

function getSafetyVariant(mol: Molecule): 'safe' | 'caution' | 'concern' {
  const admet = mol.admet_profile;
  if (!admet) return 'caution';
  if (admet.herg_inhibitor > 0.5 || admet.ames_mutagenicity > 0.5) return 'concern';
  if (admet.herg_inhibitor > 0.3 || admet.dili_risk > 0.5) return 'caution';
  return 'safe';
}

export function CandidatesTab({ molecules, jobId }: Props) {
  const [selected, setSelected] = useState<Molecule | null>(null);
  const [filter, setFilter] = useState<'all' | 'safe' | 'caution'>('all');

  const filtered = molecules.filter((mol) => {
    if (filter === 'all') return true;
    const v = getSafetyVariant(mol);
    if (filter === 'safe') return v === 'safe';
    if (filter === 'caution') return v === 'caution' || v === 'concern';
    return true;
  });

  return (
    <div className="flex flex-col gap-6 py-6">
      {/* Safety Heatmap */}
      <SafetyHeatmap
        molecules={filtered}
        onSelect={setSelected}
        selected={selected}
      />

      {/* Controls row */}
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div className="flex items-center gap-2">
          {(['all', 'safe', 'caution'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-colors border ${
                filter === f
                  ? 'bg-gray-800 border-gray-600 text-white'
                  : 'border-gray-800 text-gray-500 hover:text-gray-300 hover:border-gray-700'
              }`}
            >
              {f === 'all' ? 'All' : f === 'safe' ? 'Safe only' : 'With concerns'}
            </button>
          ))}
          <span className="text-xs text-gray-600 font-mono ml-1">{filtered.length} molecules</span>
        </div>
        <ExportButtons molecules={molecules} jobId={jobId} />
      </div>

      {/* Table */}
      <MoleculeTable molecules={filtered} onSelect={setSelected} />

      {/* Detail panel */}
      {selected && (
        <div className="border border-gray-800 rounded-xl overflow-hidden">
          <div className="px-5 py-3 border-b border-gray-800 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="text-sm font-mono font-medium text-white">{selected.name}</span>
              <Badge variant={getSafetyVariant(selected)}>
                {getSafetyVariant(selected)}
              </Badge>
            </div>
            <button
              onClick={() => setSelected(null)}
              className="text-gray-600 hover:text-gray-400 transition"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <div className="p-5 flex flex-col gap-5">
            {/* 2D Structure */}
            {selected.smiles && (
              <div className="flex justify-center">
                <MoleculeView smiles={selected.smiles} name={selected.name} size={220} />
              </div>
            )}

            {/* Radar charts + ADMET detail */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <ScoreRadar molecule={selected} />
              <ADMETRadar admet={selected.admet_profile} name={selected.name} />
              {selected.admet_profile && (
                <ADMETPanel admet={selected.admet_profile} moleculeName={selected.name} />
              )}
            </div>

            {/* SMILES */}
            <div className="bg-gray-900/50 border border-gray-800 rounded-lg p-4">
              <p className="text-xs font-mono text-gray-500 uppercase tracking-widest mb-2">SMILES</p>
              <div className="flex items-start gap-3">
                <code className="text-sm font-mono text-gray-300 break-all flex-1">{selected.smiles}</code>
                <button
                  onClick={() => navigator.clipboard.writeText(selected.smiles)}
                  className="shrink-0 px-3 py-1.5 rounded-lg bg-gray-800 hover:bg-gray-700 text-xs text-gray-400 hover:text-white transition border border-gray-700 font-mono"
                >
                  Copy
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Export Panel */}
      <ExportPanel molecules={molecules} jobId={jobId} />
    </div>
  );
}
