import { useState, useEffect } from 'react';
import {
  BUILTIN_HOOKS,
  loadEnabledHooks,
  saveEnabledHooks,
} from '../../utils/designerHooks';

interface Props {
  open: boolean;
  onClose: () => void;
}

// Slide-down panel listing all built-in hooks with per-hook toggles. The
// state is persisted in localStorage so it survives reloads and follows the
// user across sessions on the same machine.
export function HooksPanel({ open, onClose }: Props) {
  const [enabled, setEnabled] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (open) setEnabled(loadEnabledHooks());
  }, [open]);

  if (!open) return null;

  function toggle(id: string) {
    setEnabled((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      saveEnabledHooks(next);
      return next;
    });
  }

  return (
    <div
      className="border-b border-gray-200 bg-white shadow-sm"
      role="region"
      aria-label="Designer hooks"
    >
      <div className="flex items-center justify-between px-4 py-2 border-b border-gray-100">
        <span className="text-xs font-semibold uppercase tracking-wider text-gray-600">
          Automation hooks
        </span>
        <button
          type="button"
          onClick={onClose}
          className="text-xs text-gray-500 hover:text-gray-900"
          aria-label="Close hooks panel"
        >
          Close
        </button>
      </div>
      <ul className="divide-y divide-gray-100">
        {BUILTIN_HOOKS.map((h) => {
          const on = enabled[h.id] ?? h.defaultEnabled;
          return (
            <li key={h.id} className="flex items-start gap-3 px-4 py-2">
              <button
                type="button"
                role="switch"
                aria-checked={on}
                aria-label={`Toggle ${h.label}`}
                onClick={() => toggle(h.id)}
                className={`mt-0.5 relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
                  on ? 'bg-blue-500' : 'bg-gray-300'
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                    on ? 'translate-x-4' : 'translate-x-0.5'
                  }`}
                />
              </button>
              <div className="flex-1 min-w-0">
                <div className="text-sm font-medium text-gray-900">{h.label}</div>
                <div className="text-xs text-gray-500">{h.description}</div>
                <div className="text-[10px] font-mono text-gray-400 mt-0.5">
                  event: {h.event}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
