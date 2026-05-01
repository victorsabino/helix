// Designer hooks — client-side event bus that reacts to designer state
// changes (iterate / improve / tox-flag / toggle-change). Hook registrations
// are persisted per-user in localStorage; each hook is user-toggleable so
// power users can enable the automations they want and ignore the rest.
//
// This is intentionally client-only: no backend tables, no server-side state.
// Hooks are fire-and-forget reactions to events the Designer page already
// emits. The bus is a thin wrapper around a Map so we don't pull in a
// full pub/sub library.

export type HookEventName =
  | 'iterate'        // a new iteration was added
  | 'improve'        // composite score increased vs previous iteration
  | 'tox_flag'       // a reviewer or ADMET call surfaced a high-severity safety finding
  | 'toggle_change'; // user toggled an avoid/prefer chip

export interface HookEvent {
  name: HookEventName;
  // Payload shape varies per event; keep it loose.
  data: Record<string, unknown>;
  timestamp: number;
}

export type HookHandler = (event: HookEvent) => void | Promise<void>;

export interface HookDefinition {
  id: string;
  event: HookEventName;
  label: string;
  description: string;
  // True → hook is enabled. Persisted in localStorage under HOOKS_KEY.
  defaultEnabled: boolean;
}

export const BUILTIN_HOOKS: HookDefinition[] = [
  {
    id: 'auto_score_on_iterate',
    event: 'iterate',
    label: 'Auto-score new iterations',
    description: 'Run RDKit scoring the moment a new iteration is created.',
    defaultEnabled: true,
  },
  {
    id: 'save_on_improve',
    event: 'improve',
    label: 'Save on improvement',
    description: 'Mark a new iteration as best (star it) when its composite score beats the previous best.',
    defaultEnabled: true,
  },
  {
    id: 'warn_on_tox_flag',
    event: 'tox_flag',
    label: 'Warn on toxicity flag',
    description: 'Surface a toast when a reviewer or ADMET call reports a high-severity safety finding.',
    defaultEnabled: true,
  },
  {
    id: 'reevaluate_on_toggle_change',
    event: 'toggle_change',
    label: 'Re-evaluate on goal change',
    description: 'Automatically re-score the working molecule when an avoid or prefer chip changes.',
    defaultEnabled: false,
  },
];

const HOOKS_KEY = 'helix_designer_hooks_enabled';

export function loadEnabledHooks(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(HOOKS_KEY);
    if (!raw) {
      return Object.fromEntries(
        BUILTIN_HOOKS.map((h) => [h.id, h.defaultEnabled]),
      );
    }
    const parsed = JSON.parse(raw) as Record<string, boolean>;
    // Fill in any newly added hooks with their defaults.
    for (const h of BUILTIN_HOOKS) {
      if (!(h.id in parsed)) parsed[h.id] = h.defaultEnabled;
    }
    return parsed;
  } catch {
    return Object.fromEntries(
      BUILTIN_HOOKS.map((h) => [h.id, h.defaultEnabled]),
    );
  }
}

export function saveEnabledHooks(enabled: Record<string, boolean>): void {
  try {
    localStorage.setItem(HOOKS_KEY, JSON.stringify(enabled));
  } catch {
    /* quota or private mode — ignore */
  }
}

// Minimal pub/sub used by MoleculeDesignerPage to emit events and by this
// module to run registered handlers.
class HookBus {
  private handlers = new Map<HookEventName, Set<HookHandler>>();

  on(event: HookEventName, handler: HookHandler): () => void {
    let set = this.handlers.get(event);
    if (!set) {
      set = new Set();
      this.handlers.set(event, set);
    }
    set.add(handler);
    return () => set?.delete(handler);
  }

  emit(event: HookEventName, data: Record<string, unknown> = {}): void {
    const set = this.handlers.get(event);
    if (!set || set.size === 0) return;
    const evt: HookEvent = { name: event, data, timestamp: Date.now() };
    // Run all handlers; swallow individual errors so one bad hook never
    // breaks the others.
    for (const h of set) {
      try {
        const result = h(evt);
        if (result instanceof Promise) {
          result.catch((err) => {
            // eslint-disable-next-line no-console
            console.warn('[designer-hook] handler rejected', event, err);
          });
        }
      } catch (err) {
        // eslint-disable-next-line no-console
        console.warn('[designer-hook] handler threw', event, err);
      }
    }
  }

  clear(): void {
    this.handlers.clear();
  }
}

export const designerHookBus = new HookBus();
