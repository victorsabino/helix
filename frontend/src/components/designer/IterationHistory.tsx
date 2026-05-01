import type { Iteration } from '../../types/designer';
import { findBestIteration } from '../../utils/designer';
import { IterationCard } from './IterationCard';

interface Props {
  iterations: Iteration[];
  currentIterationId: string | null;
  onSelect: (id: string) => void;
  onRevert: (id: string) => void;
}

export function IterationHistory({
  iterations,
  currentIterationId,
  onSelect,
  onRevert,
}: Props) {
  const best = findBestIteration(iterations);

  return (
    <div className="hidden md:flex w-72 shrink-0 border-l border-gray-200 flex-col bg-white">
      <div className="px-4 py-3 border-b border-gray-200 shrink-0">
        <p className="text-xs font-mono text-gray-500 uppercase tracking-wider">Iteration History</p>
        <p className="text-[10px] text-gray-400 mt-0.5">
          {iterations.length} iteration{iterations.length === 1 ? '' : 's'}
          {best && ` · best ${best.scores.composite.toFixed(3)}`}
        </p>
      </div>
      <div className="flex-1 overflow-y-auto">
        {iterations.length === 0 && (
          <p className="text-xs text-gray-400 text-center px-4 py-8">
            No iterations yet. Generate or sketch a molecule to start.
          </p>
        )}
        {iterations.map((iter, idx) => (
          <IterationCard
            key={iter.id}
            iteration={iter}
            isCurrent={iter.id === currentIterationId}
            isBest={iter.id === best?.id}
            prevIteration={idx > 0 ? iterations[idx - 1] : null}
            index={idx}
            onSelect={() => onSelect(iter.id)}
            onRevert={() => onRevert(iter.id)}
          />
        ))}
      </div>
    </div>
  );
}
