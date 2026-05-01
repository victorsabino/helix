import { useState } from 'react';
import { useRuns } from '../hooks/useRuns';
import type { Molecule } from '../types';
import { ScoreRadar } from './ScoreRadar';

function BestMol(molecules: Molecule[]): Molecule | null {
  if (molecules.length === 0) return null;
  return molecules.reduce((best, m) => (m.binding_affinity < best.binding_affinity ? m : best));
}

export function ComparisonView() {
  const { runs } = useRuns();
  const completedRuns = runs.filter((r) => r.status === 'completed' && r.molecules && r.molecules.length > 0);
  const [selected, setSelected] = useState<string[]>([]);

  const toggle = (id: string) => {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 3 ? [...prev, id] : prev
    );
  };

  const selectedRuns = completedRuns.filter((r) => selected.includes(r.id));

  if (completedRuns.length === 0) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] text-center">
        <p className="text-gray-500">No completed runs yet. Complete at least two analyses to compare them.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold text-gray-900 mb-1">Compare Runs</h1>
        <p className="text-gray-400 text-sm">Select up to 3 completed runs to compare side-by-side.</p>
      </div>

      <div className="flex flex-col gap-2">
        {completedRuns.map((run) => (
          <button
            key={run.id}
            onClick={() => toggle(run.id)}
            className={`flex items-center gap-3 px-4 py-3 rounded-xl border text-left transition-colors ${
              selected.includes(run.id)
                ? 'bg-blue-50 border-blue-400 text-gray-900'
                : 'bg-white border-gray-200 text-gray-400 hover:border-gray-300'
            }`}
          >
            <div className={`w-4 h-4 rounded border-2 flex items-center justify-center shrink-0 ${
              selected.includes(run.id) ? 'bg-blue-500 border-blue-500' : 'border-gray-300'
            }`}>
              {selected.includes(run.id) && (
                <svg className="w-3 h-3 text-gray-900" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                </svg>
              )}
            </div>
            <div>
              <span className="font-medium text-gray-900">{run.gene} {run.variant}</span>
              <span className="text-xs text-gray-500 font-mono ml-2">
                {run.molecules!.length} candidates &middot; {new Date(run.createdAt).toLocaleDateString()}
              </span>
            </div>
          </button>
        ))}
      </div>

      {selectedRuns.length >= 2 && (
        <div>
          <h2 className="text-base font-bold text-gray-900 mb-4">Side-by-Side Comparison</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {selectedRuns.map((run) => {
              const best = BestMol(run.molecules!);
              const top3 = [...run.molecules!].sort((a, b) => a.rank - b.rank).slice(0, 3);
              return (
                <div key={run.id} className="bg-white border border-gray-200 rounded-xl p-5 flex flex-col gap-4">
                  <div>
                    <h3 className="font-bold text-gray-900">{run.gene} {run.variant}</h3>
                    <p className="text-xs text-gray-500 font-mono">{new Date(run.createdAt).toLocaleDateString()}</p>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div>
                      <p className="text-xs text-gray-600 font-mono uppercase">Candidates</p>
                      <p className="text-gray-900 font-mono">{run.molecules!.length}</p>
                    </div>
                    <div>
                      <p className="text-xs text-gray-600 font-mono uppercase">Best Affinity</p>
                      <p className={`font-mono ${(best?.binding_affinity ?? 0) < -8 ? 'text-emerald-400' : 'text-amber-400'}`}>
                        {best?.binding_affinity.toFixed(2) ?? '—'} kcal/mol
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-gray-600 font-mono uppercase">Avg QED</p>
                      <p className="text-gray-900 font-mono">
                        {(run.molecules!.reduce((s, m) => s + m.qed_score, 0) / run.molecules!.length).toFixed(3)}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-gray-600 font-mono uppercase">Lipinski Pass</p>
                      <p className="text-gray-900 font-mono">
                        {run.molecules!.filter((m) => m.lipinski_pass).length}/{run.molecules!.length}
                      </p>
                    </div>
                  </div>

                  <ScoreRadar molecule={best} />

                  <div>
                    <p className="text-xs text-gray-600 font-mono uppercase mb-2">Top Candidates</p>
                    <div className="flex flex-col gap-1">
                      {top3.map((m) => (
                        <div key={m.id || m.smiles} className="flex items-center justify-between">
                          <span className="text-xs text-gray-400 truncate">{m.name}</span>
                          <span className={`text-xs font-mono ${m.binding_affinity < -8 ? 'text-emerald-400' : 'text-gray-400'}`}>
                            {m.binding_affinity.toFixed(2)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
