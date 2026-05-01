import { useState } from 'react';
import type { Molecule } from '../../types';
import { getMolSvgUrl } from '../../api/client';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8001';

interface SynthStep {
  reactants: string[];
  product: string;
  reaction: string;
  confidence: number;
}

interface SynthRoute {
  steps: SynthStep[];
  score: number;
}

interface SynthResult {
  routes: SynthRoute[];
  starting_materials: string[];
}

interface Props {
  molecules: Molecule[];
}

export function SynthesisTab({ molecules }: Props) {
  const top10 = [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 10);
  const [selectedMol, setSelectedMol] = useState<Molecule | null>(null);
  const [result, setResult] = useState<SynthResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function analyze(mol: Molecule) {
    setSelectedMol(mol);
    setResult(null);
    setError(null);
    setLoading(true);
    try {
      const resp = await fetch(`${API_BASE}/api/retrosynthesis/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ smiles: mol.smiles }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      setResult(await resp.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 py-6">
      <div>
        <h2 className="text-sm font-semibold text-gray-700">Retrosynthesis Analysis</h2>
        <p className="text-xs text-gray-400 mt-1">Select a candidate to predict synthesis routes. Shows how to make the molecule from commercially available starting materials.</p>
      </div>

      {/* Molecule selector */}
      <div className="flex flex-wrap gap-2">
        {top10.map((mol) => (
          <button
            key={mol.id || mol.smiles}
            onClick={() => analyze(mol)}
            className={`flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-mono border transition-colors ${
              selectedMol?.smiles === mol.smiles
                ? 'bg-emerald-50 border-emerald-400 text-emerald-800'
                : 'border-gray-200 text-gray-500 hover:border-gray-300 hover:text-gray-700 bg-white'
            }`}
          >
            <img src={getMolSvgUrl(mol.smiles, 48, 48)} alt="" className="w-10 h-10" />
            {mol.name}
          </button>
        ))}
      </div>

      {/* Loading */}
      {loading && (
        <div className="border border-gray-200 rounded-xl p-12 flex items-center justify-center bg-white">
          <div className="flex items-center gap-3 text-gray-500">
            <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm">Analyzing retrosynthesis routes...</span>
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="border border-red-200 bg-red-50 rounded-xl px-4 py-3 text-red-600 text-sm">{error}</div>
      )}

      {/* Results */}
      {result && selectedMol && (
        <div className="flex flex-col gap-4">
          {/* Target molecule */}
          <div className="border border-gray-200 rounded-xl bg-white p-4 flex items-center gap-4">
            <img src={getMolSvgUrl(selectedMol.smiles, 120, 120)} alt="" className="w-24 h-24 object-contain" />
            <div>
              <p className="font-mono font-semibold text-gray-900">{selectedMol.name}</p>
              <p className="text-xs text-gray-400 font-mono mt-1">{selectedMol.smiles}</p>
              <p className="text-xs text-gray-500 mt-2">{result.routes.length} synthesis route{result.routes.length !== 1 ? 's' : ''} found</p>
            </div>
          </div>

          {/* Routes */}
          {result.routes.map((route, ri) => (
            <div key={ri} className="border border-gray-200 rounded-xl bg-white overflow-hidden shadow-sm">
              <div className="px-4 py-3 bg-gray-50 border-b border-gray-200 flex items-center justify-between">
                <span className="text-xs font-semibold text-gray-700">Route {ri + 1}</span>
                <span className="text-xs text-gray-400 font-mono">Score: {route.score.toFixed(2)} | {route.steps.length} step{route.steps.length !== 1 ? 's' : ''}</span>
              </div>
              <div className="p-4 flex flex-col gap-3">
                {route.steps.map((step, si) => (
                  <div key={si} className="flex items-center gap-3 flex-wrap">
                    {/* Reactants */}
                    <div className="flex items-center gap-2">
                      {step.reactants.map((r, ri2) => (
                        <div key={ri2} className="flex items-center gap-1">
                          {ri2 > 0 && <span className="text-gray-400 text-lg">+</span>}
                          <div className="border border-gray-200 rounded-lg p-1.5 bg-white">
                            <img src={getMolSvgUrl(r, 96, 96)} alt="" className="w-24 h-24 object-contain" />
                          </div>
                        </div>
                      ))}
                    </div>

                    {/* Arrow */}
                    <div className="flex flex-col items-center px-3 gap-1 min-w-[80px]">
                      <svg width="48" height="20" viewBox="0 0 48 20" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <line x1="2" y1="10" x2="42" y2="10" stroke="#9ca3af" strokeWidth="2" strokeLinecap="round" />
                        <path d="M38 4 L46 10 L38 16" stroke="#9ca3af" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
                      </svg>
                      <span className="text-xs text-gray-500 font-mono text-center leading-tight">{step.reaction}</span>
                      <span className="text-xs text-emerald-500 font-mono">{(step.confidence * 100).toFixed(0)}%</span>
                    </div>

                    {/* Product */}
                    <div className="border border-emerald-200 rounded-lg p-1.5 bg-emerald-50">
                      <img src={getMolSvgUrl(step.product, 96, 96)} alt="" className="w-24 h-24 object-contain" />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}

          {/* Starting materials */}
          {result.starting_materials.length > 0 && (
            <div className="border border-gray-200 rounded-xl bg-white p-4">
              <p className="text-xs font-semibold text-gray-700 mb-3">Required Starting Materials</p>
              <div className="flex flex-wrap gap-2">
                {result.starting_materials.map((sm, i) => (
                  <div key={i} className="flex items-center gap-2 px-3 py-2 rounded-lg border border-gray-200 bg-gray-50">
                    <img src={getMolSvgUrl(sm, 56, 56)} alt="" className="w-14 h-14 object-contain" />
                    <span className="text-xs font-mono text-gray-600 max-w-[200px] truncate">{sm}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.routes.length === 0 && (
            <div className="border border-gray-200 rounded-xl p-8 text-center text-gray-400 text-sm bg-white">
              No retrosynthesis routes found for this molecule. The structure may be too simple or too complex for rule-based analysis.
            </div>
          )}
        </div>
      )}

      {!selectedMol && !loading && (
        <div className="border border-gray-200 rounded-xl p-12 text-center text-gray-400 text-sm bg-white">
          Select a candidate molecule above to analyze its synthesis routes.
        </div>
      )}
    </div>
  );
}
