import type { Selectivity } from '../types';

interface Props {
  selectivity: Selectivity;
  moleculeName: string;
}

function AffinityBar({ label, value }: { label: string; value: number | null }) {
  if (value === null) return null;
  // Affinity is negative; range roughly -12 to 0. More negative = better.
  const pct = Math.max(0, Math.min(100, (-value / 12) * 100));
  const color = value < -8 ? 'bg-emerald-500' : value < -6 ? 'bg-amber-500' : 'bg-red-500';

  return (
    <div className="mb-3">
      <div className="flex justify-between mb-1">
        <span className="text-xs font-mono text-gray-400 uppercase">{label}</span>
        <span className="text-xs font-mono text-gray-300 tabular-nums">{value.toFixed(2)} kcal/mol</span>
      </div>
      <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function MutationViewer({ selectivity, moleculeName }: Props) {
  const { wt_affinity, mutant_affinity, selectivity: score, delta_g } = selectivity;

  const prefersMutant =
    wt_affinity !== null && mutant_affinity !== null && mutant_affinity < wt_affinity;

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest">Mutant Selectivity</h3>
        {wt_affinity !== null && mutant_affinity !== null && (
          <span className={`text-xs px-2 py-0.5 rounded-full font-mono border ${
            prefersMutant
              ? 'bg-emerald-900/50 text-emerald-400 border-emerald-800'
              : 'bg-gray-800 text-gray-400 border-gray-700'
          }`}>
            {prefersMutant ? 'Prefers mutant' : 'No preference'}
          </span>
        )}
      </div>

      <p className="text-sm text-gray-400 font-medium mb-4">{moleculeName}</p>

      <AffinityBar label="WT affinity" value={wt_affinity} />
      <AffinityBar label="Mutant affinity" value={mutant_affinity} />

      {score !== null && (
        <div className="mt-3 pt-3 border-t border-gray-800 flex items-center justify-between">
          <span className="text-xs font-mono text-gray-500 uppercase">Selectivity score</span>
          <span className={`text-sm font-mono tabular-nums font-bold ${
            score > 2 ? 'text-emerald-400' : score > 1 ? 'text-amber-400' : 'text-gray-400'
          }`}>{score.toFixed(2)}×</span>
        </div>
      )}
      {delta_g !== null && (
        <div className="mt-2 flex items-center justify-between">
          <span className="text-xs font-mono text-gray-500 uppercase">ΔΔG</span>
          <span className="text-sm font-mono tabular-nums text-gray-300">{delta_g.toFixed(2)} kcal/mol</span>
        </div>
      )}

      {score !== null && (
        <p className="text-xs text-gray-600 font-mono mt-3">
          {score > 2
            ? 'Strong preference for mutant over wild-type.'
            : score > 1.2
            ? 'Moderate selectivity toward mutant.'
            : 'Minimal selectivity difference observed.'}
        </p>
      )}
    </div>
  );
}
