import { useState } from 'react';
import type { PlanStep } from '../../api/designer';

interface Props {
  steps: PlanStep[];
  onApprove: (steps: PlanStep[]) => void;
  onCancel: () => void;
  running?: boolean;
  currentStepId?: string | null;
  completedStepIds?: string[];
}

const ACTION_LABELS: Record<PlanStep['action'], string> = {
  generate: 'Generate',
  modify: 'Modify',
  score: 'Score',
  dock: 'Dock',
  admet: 'ADMET',
  iterate: 'Iterate',
  explain: 'Explain',
};

// Claude-Code-style plan proposal card. Shows numbered steps with checkboxes
// the user can toggle before clicking "Run plan" to execute them sequentially.
export function PlanCard({
  steps,
  onApprove,
  onCancel,
  running = false,
  currentStepId = null,
  completedStepIds = [],
}: Props) {
  const [enabled, setEnabled] = useState<Record<string, boolean>>(
    Object.fromEntries(steps.map((s) => [s.id, true])),
  );

  const toggled = steps.filter((s) => enabled[s.id]);
  const completedSet = new Set(completedStepIds);

  return (
    <div
      className="border border-blue-200 rounded-lg bg-blue-50/40 p-3 my-2"
      role="region"
      aria-label="Proposed plan"
    >
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <svg
            className="w-4 h-4 text-blue-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"
            />
          </svg>
          <span className="text-sm font-semibold text-gray-900">
            {running ? 'Running plan…' : 'Proposed plan'}
          </span>
          <span className="text-xs text-gray-500">
            ({toggled.length} step{toggled.length === 1 ? '' : 's'})
          </span>
        </div>
      </div>

      <ol className="space-y-1.5 mb-3">
        {steps.map((step, i) => {
          const done = completedSet.has(step.id);
          const active = currentStepId === step.id;
          return (
            <li
              key={step.id}
              className={`flex items-start gap-2 text-sm px-2 py-1 rounded ${
                active ? 'bg-blue-100' : ''
              }`}
            >
              <input
                type="checkbox"
                checked={enabled[step.id] ?? true}
                disabled={running}
                onChange={(e) =>
                  setEnabled((prev) => ({ ...prev, [step.id]: e.target.checked }))
                }
                className="mt-1 accent-blue-500"
                aria-label={`Include step ${i + 1}: ${step.description}`}
              />
              <span className="font-mono text-xs text-gray-500 mt-0.5 shrink-0">
                {i + 1}.
              </span>
              <span
                className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-mono uppercase shrink-0 mt-0.5 ${
                  done
                    ? 'bg-blue-100 text-blue-700 border border-blue-300'
                    : active
                    ? 'bg-amber-100 text-amber-800 border border-amber-300'
                    : 'bg-gray-100 text-gray-600 border border-gray-200'
                }`}
              >
                {ACTION_LABELS[step.action] || step.action}
              </span>
              <span className="text-gray-800 flex-1">{step.description}</span>
              {done && (
                <span
                  className="text-blue-600 text-xs shrink-0"
                  aria-label="Step complete"
                >
                  ✓
                </span>
              )}
              {active && (
                <span
                  className="text-amber-600 text-xs shrink-0 animate-pulse"
                  aria-label="Step running"
                >
                  ●
                </span>
              )}
            </li>
          );
        })}
      </ol>

      {!running && (
        <div className="flex items-center gap-2 justify-end">
          <button
            type="button"
            onClick={onCancel}
            className="text-xs px-2 py-1 text-gray-600 hover:text-gray-900"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => onApprove(toggled)}
            disabled={toggled.length === 0}
            className="text-xs px-3 py-1 rounded bg-blue-500 text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Run plan ({toggled.length})
          </button>
        </div>
      )}
    </div>
  );
}
