import { useState } from 'react';
import { findSimilarMolecules, getMolSvgUrl } from '../../api/client';
import type { SimilarMolecule } from '../../api/client';

// ─── Similarity badge color ───────────────────────────────────────────────────

function simColor(sim: number): string {
  if (sim >= 0.9) return 'bg-emerald-100 text-emerald-700 border-emerald-200';
  if (sim >= 0.7) return 'bg-amber-100 text-amber-700 border-amber-200';
  return 'bg-gray-100 text-gray-600 border-gray-200';
}

function simDot(sim: number): string {
  if (sim >= 0.9) return 'bg-emerald-400';
  if (sim >= 0.7) return 'bg-amber-400';
  return 'bg-gray-300';
}

// ─── Status badge ─────────────────────────────────────────────────────────────

const STATUS_STYLES: Record<string, string> = {
  saved: 'bg-gray-100 text-gray-600',
  reviewing: 'bg-blue-50 text-blue-700',
  promising: 'bg-amber-50 text-amber-700',
  synthesis: 'bg-purple-50 text-purple-700',
  testing: 'bg-orange-50 text-orange-700',
  active: 'bg-emerald-50 text-emerald-700',
  rejected: 'bg-red-50 text-red-700',
};

// ─── Result card ──────────────────────────────────────────────────────────────

function ResultCard({ mol }: { mol: SimilarMolecule }) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4 flex items-start gap-4 hover:border-gray-300 hover:shadow-sm transition-all">
      {mol.smiles ? (
        <img
          src={getMolSvgUrl(mol.smiles, 100, 100)}
          alt={mol.name ?? 'molecule'}
          className="w-20 h-20 rounded-lg border border-gray-100 bg-gray-50 object-contain shrink-0"
        />
      ) : (
        <div className="w-20 h-20 rounded-lg border border-gray-100 bg-gray-50 flex items-center justify-center text-gray-300 shrink-0">
          <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <circle cx="5" cy="12" r="2" />
            <circle cx="19" cy="6" r="2" />
            <circle cx="19" cy="18" r="2" />
            <path strokeLinecap="round" d="M7 12h5m2.5-4.5L12 12l4.5 4.5" />
          </svg>
        </div>
      )}

      <div className="flex-1 min-w-0">
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="font-semibold text-sm text-gray-900">{mol.name ?? 'Unnamed'}</p>
            {mol.project_name && (
              <p className="text-xs text-gray-400 mt-0.5">Project: {mol.project_name}</p>
            )}
          </div>
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-semibold border shrink-0 ${simColor(mol.similarity)}`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${simDot(mol.similarity)}`} />
            {(mol.similarity * 100).toFixed(0)}%
          </span>
        </div>

        <div className="flex items-center gap-3 mt-2 flex-wrap">
          {mol.binding_score != null && (
            <span className="text-xs text-gray-500">
              Vina: <span className="font-medium text-gray-700">{mol.binding_score.toFixed(2)}</span>
            </span>
          )}
          {mol.qed != null && (
            <span className="text-xs text-gray-500">
              QED: <span className="font-medium text-gray-700">{mol.qed.toFixed(3)}</span>
            </span>
          )}
          {mol.status && (
            <span
              className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium ${STATUS_STYLES[mol.status] ?? STATUS_STYLES.saved}`}
            >
              {mol.status}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Main component ───────────────────────────────────────────────────────────

interface SimilaritySearchProps {
  /** Pre-fill the SMILES input */
  initialSmiles?: string;
  /** Show as a compact embedded mode (no title) */
  embedded?: boolean;
}

export function SimilaritySearch({ initialSmiles = '', embedded = false }: SimilaritySearchProps) {
  const [smiles, setSmiles] = useState(initialSmiles);
  const [threshold, setThreshold] = useState(0.7);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<SimilarMolecule[] | null>(null);
  const [totalSearched, setTotalSearched] = useState(0);
  const [error, setError] = useState('');

  const handleSearch = async () => {
    if (!smiles.trim()) return;
    setLoading(true);
    setError('');
    try {
      const res = await findSimilarMolecules(smiles.trim(), threshold, 20);
      if (res.error) {
        setError(res.error);
        setResults(null);
      } else {
        setResults(res.results);
        setTotalSearched(res.total_searched);
      }
    } catch {
      setError('Search failed. Please try again.');
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSearch();
  };

  return (
    <div className={embedded ? '' : 'bg-white border border-gray-200 rounded-xl p-6'}>
      {!embedded && (
        <h3 className="text-base font-semibold text-gray-900 mb-4">Find Similar Molecules</h3>
      )}

      {/* Input row */}
      <div className="flex items-center gap-2 mb-4">
        <input
          value={smiles}
          onChange={(e) => setSmiles(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Paste SMILES (e.g. CC(=O)Oc1ccccc1C(=O)O)"
          className="flex-1 text-sm font-mono border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-emerald-200 focus:border-emerald-400"
        />
        <button
          onClick={handleSearch}
          disabled={!smiles.trim() || loading}
          className="px-4 py-2 bg-gray-900 text-white text-sm rounded-lg hover:bg-gray-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
        >
          {loading ? 'Searching…' : 'Search'}
        </button>
      </div>

      {/* Threshold slider */}
      <div className="flex items-center gap-3 mb-5">
        <label className="text-xs text-gray-500 shrink-0">Threshold</label>
        <input
          type="range"
          min={0.5}
          max={1.0}
          step={0.05}
          value={threshold}
          onChange={(e) => setThreshold(parseFloat(e.target.value))}
          className="flex-1 accent-emerald-500"
        />
        <span className="text-xs font-mono text-gray-700 w-8 text-right">{threshold.toFixed(2)}</span>
      </div>

      {/* Error */}
      {error && (
        <div className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2 mb-4">
          {error}
        </div>
      )}

      {/* Results */}
      {results !== null && (
        <div>
          <p className="text-xs text-gray-400 mb-3">
            {results.length} result{results.length !== 1 ? 's' : ''} from {totalSearched} molecules searched
          </p>
          {results.length === 0 ? (
            <div className="bg-gray-50 border border-gray-100 rounded-xl p-8 text-center">
              <p className="text-sm text-gray-500">No molecules found above {(threshold * 100).toFixed(0)}% similarity</p>
              <p className="text-xs text-gray-400 mt-1">Try lowering the threshold</p>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {results.map((mol, i) => (
                <ResultCard key={mol.id ?? i} mol={mol} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
