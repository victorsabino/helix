import { useEffect, useRef, useState } from 'react';
import type { DesignGoal } from '../../types/designer';
import { fetchDrugStarters, type DrugStarter } from '../../api/designer';
import { getMolSvgUrl } from '../../api/client';

interface Props {
  goal: DesignGoal;
  onPick: (starter: DrugStarter) => void;
}

// Debounced, AbortController-aware starter lookup. Refetches whenever the
// goal's ranked inputs change and renders the top results as horizontally
// scrollable cards.
export function StarterCarousel({ goal, onPick }: Props) {
  const [starters, setStarters] = useState<DrugStarter[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const queryKey = JSON.stringify({
    c: goal.conditions[0] || '',
    t: goal.targets,
    e: goal.effects,
    a: goal.avoid,
    p: goal.prefer,
  });

  useEffect(() => {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    const timer = setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchDrugStarters(
          {
            condition: goal.conditions[0],
            targets: goal.targets,
            effects: goal.effects,
            avoid: goal.avoid,
            prefer: goal.prefer,
            limit: 5,
          },
          ctrl.signal,
        );
        if (ctrl.signal.aborted) return;
        setStarters(res.starters);
        if (res.error) setError(res.error);
      } catch (e) {
        if ((e as { name?: string }).name !== 'AbortError' && !ctrl.signal.aborted) {
          setError(String(e));
        }
      } finally {
        if (!ctrl.signal.aborted) setLoading(false);
      }
    }, 250);

    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queryKey]);

  if (!loading && starters.length === 0 && !error) {
    return (
      <div className="mt-2 text-xs text-gray-400 italic">
        Set a condition or target to see suggested drug starting points.
      </div>
    );
  }

  return (
    <div className="mt-3">
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[10px] font-mono uppercase tracking-wider text-gray-500">
          Suggested starting points
        </span>
        {loading && (
          <span className="text-[10px] text-gray-400 italic">Ranking…</span>
        )}
      </div>
      {error && (
        <div className="text-xs text-orange-600 border border-orange-200 bg-orange-50 rounded px-2 py-1 mb-2">
          {error}
        </div>
      )}
      <div
        className="flex gap-2 overflow-x-auto pb-2 -mx-1 px-1"
        role="list"
        aria-label="Suggested drug starting points"
      >
        {starters.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => onPick(s)}
            role="listitem"
            className="shrink-0 w-40 border border-gray-200 rounded-md p-2 bg-white hover:border-blue-400 hover:shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-400 text-left transition"
            title={`${s.name}: ${s.indication}`}
          >
            <div className="h-20 flex items-center justify-center bg-gray-50 rounded mb-1 overflow-hidden">
              <img
                src={getMolSvgUrl(s.smiles, 160, 80)}
                alt={`${s.name} structure`}
                className="max-h-full max-w-full"
                loading="lazy"
              />
            </div>
            <div className="text-xs font-semibold text-gray-900 truncate">
              {s.name}
            </div>
            <div className="text-[10px] text-gray-500 truncate">
              {s.target_class.replace(/_/g, ' ')}
            </div>
            <div className="flex flex-wrap gap-0.5 mt-1">
              {s.targets.slice(0, 2).map((t) => (
                <span
                  key={t}
                  className="text-[9px] px-1 py-0.5 bg-blue-50 text-blue-700 rounded border border-blue-100"
                >
                  {t}
                </span>
              ))}
            </div>
            <div className="text-[9px] text-gray-400 mt-1 font-mono">
              QED {s.properties.qed.toFixed(2)} · MW {Math.round(s.properties.mw)}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
