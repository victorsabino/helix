import { getMolSvgUrl } from '../../api/client';
import type { Iteration } from '../../types/designer';
import { computeScoreDelta } from '../../utils/designer';

interface Props {
  iteration: Iteration;
  isCurrent: boolean;
  isBest: boolean;
  prevIteration: Iteration | null;
  index: number;
  onSelect: () => void;
  onRevert: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  start: 'Start',
  mol2mol: 'Mol2Mol',
  user: 'User edit',
  generate: 'REINVENT4',
  paste: 'Pasted',
  revert: 'Reverted',
};

export function IterationCard({
  iteration,
  isCurrent,
  isBest,
  prevIteration,
  index,
  onSelect,
  onRevert,
}: Props) {
  const delta = computeScoreDelta(iteration, prevIteration);
  const arrowColor = {
    up: 'text-blue-600',
    down: 'text-orange-500',
    flat: 'text-gray-400',
  }[delta.direction];

  return (
    <div
      className={`group relative border-l-2 pl-3 pr-2 py-2 cursor-pointer transition-colors ${
        isCurrent
          ? 'border-emerald-500 bg-emerald-50/50'
          : 'border-gray-200 hover:bg-gray-50'
      }`}
      onClick={onSelect}
    >
      <div className="flex items-start gap-2">
        <img
          src={getMolSvgUrl(iteration.smiles, 48, 48)}
          alt=""
          className="w-10 h-10 rounded border border-gray-200 bg-white shrink-0"
          loading="lazy"
        />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-1 text-[11px] font-mono">
            <span className="text-gray-500">#{index + 1}</span>
            {isBest && <span title="Best score">{'\u2B50'}</span>}
            {isCurrent && <span className="text-emerald-600 font-medium">current</span>}
            <span className="ml-auto text-gray-400 text-[10px]">
              {SOURCE_LABELS[iteration.source] ?? iteration.source}
            </span>
          </div>
          <p className="text-[11px] text-gray-600 truncate" title={iteration.change_description}>
            {iteration.change_description || '\u2014'}
          </p>
          <div className="flex items-center gap-2 text-[10px] font-mono text-gray-500 mt-0.5">
            <span>{iteration.scores.composite.toFixed(3)}</span>
            {delta.direction !== 'flat' && (
              <span className={arrowColor}>
                {delta.direction === 'up' ? '\u2191' : '\u2193'}{Math.abs(delta.delta).toFixed(3)}
              </span>
            )}
          </div>
        </div>
      </div>
      {!isCurrent && (
        <button
          onClick={(e) => { e.stopPropagation(); onRevert(); }}
          className="absolute top-1 right-1 opacity-0 group-hover:opacity-100 text-[10px] px-1.5 py-0.5 rounded bg-white border border-gray-200 text-gray-600 hover:text-gray-900 transition-opacity"
        >
          Revert
        </button>
      )}
    </div>
  );
}
