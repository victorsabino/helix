import { useState, useCallback, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getMolSvgUrl, createProject, saveProjectMolecule, getPatient } from '../api/client';
import { renderMarkdown } from '../utils/markdown';
import { JsmeSketcher } from '../components/JsmeSketcher';
import { GoalBuilder } from '../components/designer/GoalBuilder';
import { WorkingMoleculeCard } from '../components/designer/WorkingMoleculeCard';
import { IterationHistory } from '../components/designer/IterationHistory';
import { PlanCard } from '../components/designer/PlanCard';
import { ReviewReportCard } from '../components/designer/ReviewReportCard';
import { DiffCard } from '../components/designer/DiffCard';
import { HooksPanel } from '../components/designer/HooksPanel';
import { RunningJobsPanel } from '../components/designer/RunningJobsPanel';
import { ChemFactsPanel } from '../components/designer/ChemFactsPanel';
import {
  fetchDesignerPlan,
  fetchDesignerReview,
  fetchMolDiff,
  type PlanStep,
  type ReviewReport,
} from '../api/designer';
import {
  designerHookBus,
  loadEnabledHooks,
  type HookEvent,
} from '../utils/designerHooks';
import { toast } from '../components/ui/Toast';
import type { DesignGoal, Iteration, IterationScores } from '../types/designer';
import { EMPTY_GOAL } from '../types/designer';
import {
  computeGoalCheck,
  computeScoreDelta,
  computeComposite,
  parseSlashCommand,
  evictOldIterations,
  findBestIteration,
} from '../utils/designer';

// ─── Types ────────────────────────────────────────────────────────────────────

interface Block {
  type: string;
  [key: string]: unknown;
}

interface DesignerMessage {
  id: string;
  role: 'user' | 'assistant';
  content?: string;
  blocks?: Block[];
  smiles?: string;
  timestamp: Date;
}

interface StoredSession {
  id: string;
  title: string;
  messages: DesignerMessage[];
  currentSmiles: string;
  gene?: string;
  variant?: string;
  patientId?: string;
  iterations?: Iteration[];
  currentIterationId?: string;
  createdAt: string;
  updatedAt: string;
}

type SessionMap = Record<string, StoredSession>;

// ─── Storage ──────────────────────────────────────────────────────────────────

const SESSIONS_KEY = 'helix_designer_sessions';
const GOALS_KEY = 'helix_designer_goals';

function loadGoals(): Record<string, DesignGoal> {
  try {
    const raw = localStorage.getItem(GOALS_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch { return {}; }
}

function saveGoals(g: Record<string, DesignGoal>) {
  try { localStorage.setItem(GOALS_KEY, JSON.stringify(g)); } catch {}
}

function loadSessions(): SessionMap {
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    if (!raw) return {};
    const m = JSON.parse(raw) as SessionMap;
    for (const s of Object.values(m)) {
      s.messages = s.messages.map((msg) => ({ ...msg, timestamp: new Date(msg.timestamp) }));
    }
    return m;
  } catch { return {}; }
}

function saveSessions(m: SessionMap) {
  try { localStorage.setItem(SESSIONS_KEY, JSON.stringify(m)); } catch {}
}

function autoTitle(msgs: DesignerMessage[]): string {
  const first = msgs.find((m) => m.role === 'user');
  if (!first?.content) return 'New design';
  return first.content.slice(0, 50) + (first.content.length > 50 ? '…' : '');
}

function dateGroup(d: string): string {
  const diff = Math.floor((Date.now() - new Date(d).getTime()) / 86400000);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Yesterday';
  if (diff <= 7) return 'Previous 7 days';
  return 'Older';
}

// ─── History Sidebar ──────────────────────────────────────────────────────────

function HistoryPanel({
  sessions, activeId, onSelect, onNew, onDelete,
}: {
  sessions: SessionMap;
  activeId: string;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
}) {
  const sorted = Object.values(sessions).sort(
    (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
  );
  const groups: Record<string, StoredSession[]> = {};
  for (const c of sorted) {
    const g = dateGroup(c.updatedAt);
    (groups[g] ??= []).push(c);
  }

  return (
    <div className="hidden md:flex w-64 shrink-0 border-r border-gray-200 bg-white flex-col h-full">
      <div className="p-3 border-b border-gray-100">
        <button
          onClick={onNew}
          className="flex items-center justify-center gap-2 w-full px-3 py-2.5 text-sm font-medium text-gray-700 bg-gray-50 hover:bg-gray-100 border border-gray-200 rounded-xl transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          New Design
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        {sorted.length === 0 && (
          <p className="px-4 py-8 text-xs text-gray-400 text-center">Start designing molecules</p>
        )}
        {['Today', 'Yesterday', 'Previous 7 days', 'Older']
          .filter((g) => groups[g]?.length)
          .map((group) => (
            <div key={group} className="mt-1">
              <div className="px-4 py-2 text-[10px] font-medium uppercase tracking-wider text-gray-400">
                {group}
              </div>
              {groups[group].map((session) => (
                <div
                  key={session.id}
                  onClick={() => onSelect(session.id)}
                  role="button"
                  tabIndex={0}
                  className={`group w-full text-left px-4 py-2 text-[13px] truncate flex items-center gap-2 transition-colors cursor-pointer ${
                    session.id === activeId
                      ? 'bg-emerald-50 text-emerald-900'
                      : 'text-gray-600 hover:bg-gray-50'
                  }`}
                >
                  {session.currentSmiles && (
                    <img
                      src={getMolSvgUrl(session.currentSmiles, 24, 24)}
                      alt=""
                      className="w-5 h-5 rounded shrink-0 bg-white border border-gray-100"
                    />
                  )}
                  <span className="flex-1 truncate">{session.title}</span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      if (confirm('Delete this design?')) onDelete(session.id);
                    }}
                    className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 transition-opacity"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              ))}
            </div>
          ))}
      </div>
    </div>
  );
}

// ─── Block renderers ─────────────────────────────────────────────────────────

function ToolCallBlock({ block }: { block: Block }) {
  if (block.type === 'tool_result') {
    return (
      <div className="flex items-start gap-2 py-1 pl-4 border-l-2 border-emerald-300">
        <svg className="w-3.5 h-3.5 mt-0.5 shrink-0 text-emerald-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
        </svg>
        <span className="text-xs text-gray-600">{String(block.summary || '')}</span>
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2 py-1">
      <div className="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
      <span className="text-xs font-mono text-gray-500">
        {String(block.name || '')}
        {block.args ? <span className="text-gray-400 ml-1">{String(block.args)}</span> : null}
      </span>
    </div>
  );
}

function MoleculeBlock({ block, onUse }: { block: Block; onUse?: (smiles: string) => void }) {
  const smiles = String(block.smiles || '');
  const props = block.properties as Record<string, number> | null;
  const label = String(block.label || '');
  if (!smiles) return null;

  return (
    <div className="flex items-start gap-4 bg-white border border-gray-200 rounded-xl p-4 my-2 shadow-sm">
      <img
        src={getMolSvgUrl(smiles, 200, 200)}
        alt="Molecule"
        className="w-32 h-32 rounded-lg bg-white border border-gray-100 shrink-0"
      />
      <div className="flex-1 min-w-0 space-y-2">
        {label && (
          <p className="text-xs text-emerald-700 font-semibold uppercase tracking-wider">{label}</p>
        )}
        <code className="text-xs font-mono text-gray-500 block break-all">{smiles}</code>
        {props && (
          <div className="grid grid-cols-2 gap-x-4 gap-y-1">
            {Object.entries(props).filter(([k]) => k !== 'admet').map(([k, v]) => (
              <div key={k} className="flex items-center gap-2 text-xs">
                <span className="text-gray-400 font-mono uppercase">{k}:</span>
                <span className={`font-mono font-medium ${
                  k === 'qed' ? ((v as number) > 0.5 ? 'text-blue-600' : 'text-amber-600') :
                  k === 'lipinski' ? (v ? 'text-blue-600' : 'text-orange-600') :
                  'text-gray-700'
                }`}>
                  {typeof v === 'boolean' ? (v ? 'PASS' : 'FAIL') : typeof v === 'number' ? (k === 'qed' ? v.toFixed(3) : v.toFixed(1)) : String(v)}
                </span>
              </div>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 pt-1">
          <button
            onClick={() => navigator.clipboard.writeText(smiles)}
            className="text-xs px-2.5 py-1 rounded-md bg-gray-100 hover:bg-gray-200 text-gray-700 transition-colors"
          >
            Copy SMILES
          </button>
          {onUse && (
            <button
              onClick={() => onUse(smiles)}
              className="text-xs px-2.5 py-1 rounded-md bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 transition-colors"
            >
              Use this molecule
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Message component with edit support ─────────────────────────────────────

function MessageBubble({
  msg,
  onEdit,
  onUseMolecule,
  onApprovePlan,
  onCancelPlan,
}: {
  msg: DesignerMessage;
  onEdit: (id: string, newContent: string) => void;
  onUseMolecule: (smiles: string) => void;
  onApprovePlan?: (msgId: string, blockIdx: number, steps: PlanStep[]) => void;
  onCancelPlan?: (msgId: string, blockIdx: number) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [editValue, setEditValue] = useState(msg.content || '');

  if (msg.role === 'user') {
    if (editing) {
      return (
        <div className="flex justify-end my-4">
          <div className="max-w-[70%]">
            <textarea
              value={editValue}
              onChange={(e) => setEditValue(e.target.value)}
              className="w-full bg-white border border-gray-300 rounded-2xl px-4 py-3 text-sm text-gray-900 focus:outline-none focus:border-emerald-500 resize-none"
              rows={3}
              autoFocus
            />
            <div className="flex gap-2 mt-2 justify-end">
              <button
                onClick={() => { setEditing(false); setEditValue(msg.content || ''); }}
                className="text-xs px-3 py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-700"
              >
                Cancel
              </button>
              <button
                onClick={() => { onEdit(msg.id, editValue); setEditing(false); }}
                className="text-xs px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
              >
                Save & Resubmit
              </button>
            </div>
          </div>
        </div>
      );
    }
    return (
      <div className="flex justify-end group my-4">
        <div className="max-w-[70%] bg-gray-900 rounded-2xl rounded-br-sm px-4 py-3 relative">
          <p className="text-white text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</p>
          <button
            onClick={() => setEditing(true)}
            className="absolute -left-9 top-2 opacity-0 group-hover:opacity-100 transition-opacity p-1.5 rounded-md bg-white border border-gray-200 hover:bg-gray-50"
            title="Edit message"
          >
            <svg className="w-3.5 h-3.5 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
            </svg>
          </button>
        </div>
      </div>
    );
  }

  // Assistant message
  if (!msg.blocks || msg.blocks.length === 0) return null;

  return (
    <div className="flex justify-start my-4">
      <div className="max-w-[85%] space-y-2">
        {msg.blocks.map((block, j) => {
          if (block.type === 'tool_call' || block.type === 'tool_result') return <ToolCallBlock key={j} block={block} />;
          if (block.type === 'molecule') return <MoleculeBlock key={j} block={block} onUse={onUseMolecule} />;
          if (block.type === 'plan') {
            const steps = (block.steps as PlanStep[]) || [];
            const running = Boolean(block.running);
            const currentStepId = (block.currentStepId as string | null) || null;
            const completedStepIds = (block.completedStepIds as string[]) || [];
            return (
              <PlanCard
                key={j}
                steps={steps}
                running={running}
                currentStepId={currentStepId}
                completedStepIds={completedStepIds}
                onApprove={(approved) => onApprovePlan?.(msg.id, j, approved)}
                onCancel={() => onCancelPlan?.(msg.id, j)}
              />
            );
          }
          if (block.type === 'review') {
            const reports = (block.reports as ReviewReport[]) || [];
            return <ReviewReportCard key={j} reports={reports} />;
          }
          if (block.type === 'diff') {
            return (
              <DiffCard
                key={j}
                svgA={String(block.svgA || '')}
                svgB={String(block.svgB || '')}
                sharedAtoms={Number(block.sharedAtoms || 0)}
                removedAtoms={Number(block.removedAtoms || 0)}
                addedAtoms={Number(block.addedAtoms || 0)}
                labelA={String(block.labelA || 'Before')}
                labelB={String(block.labelB || 'After')}
              />
            );
          }
          if (block.type === 'text') {
            return (
              <div
                key={j}
                className="text-gray-700 text-sm leading-relaxed"
                dangerouslySetInnerHTML={{ __html: renderMarkdown(String(block.content || '')) }}
              />
            );
          }
          return null;
        })}
      </div>
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export function MoleculeDesignerPage() {
  const [searchParams] = useSearchParams();
  const initialSmiles = searchParams.get('smiles') || '';
  const initialGene = searchParams.get('gene') || '';
  const initialVariant = searchParams.get('variant') || '';

  const [sessions, setSessions] = useState<SessionMap>(loadSessions);
  const [goals, setGoals] = useState<Record<string, DesignGoal>>(loadGoals);
  const [activeId, setActiveId] = useState<string>('');
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [sketcherCollapsed, setSketcherCollapsed] = useState(true);
  const [historyCollapsed, setHistoryCollapsed] = useState(false);
  const [goalCollapsed, setGoalCollapsed] = useState(false);
  const [savedNotice, setSavedNotice] = useState('');
  const [hooksPanelOpen, setHooksPanelOpen] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  // Refs to break circular deps AND defeat stale closures when
  // handleApprovePlan awaits sendMessage sequentially — without these, each
  // loop iteration would read a pre-loop `messages` snapshot and overwrite
  // the previous step's messages.
  const runPlanModeRef = useRef<((text: string) => Promise<void>) | null>(null);
  const runReviewRef = useRef<((sub: string, raw: string) => Promise<void>) | null>(null);
  const runDiffRef = useRef<((args: string, raw: string) => Promise<void>) | null>(null);
  const sendMessageRef = useRef<((text: string, replaceLastUserAt?: number) => Promise<void>) | null>(null);
  // Always-current messages ref so sendMessage's append path reads the
  // post-previous-iteration state instead of a frozen closure snapshot.
  const messagesRef = useRef<DesignerMessage[]>([]);
  const patientId = searchParams.get('patientId') || '';
  const goalKey = patientId || '__global__';
  const goal = goals[goalKey] || EMPTY_GOAL;

  // Patient name for goal display
  const [patientName, setPatientName] = useState('');
  useEffect(() => {
    if (!patientId) { setPatientName(''); return; }
    getPatient(patientId).then((p) => setPatientName(p.name)).catch(() => setPatientName(''));
  }, [patientId]);

  function updateGoal(newGoal: DesignGoal) {
    const prev = goals[goalKey] || EMPTY_GOAL;
    const updated = { ...goals, [goalKey]: { ...newGoal, patientId, patientName } };
    setGoals(updated);
    saveGoals(updated);
    // Fire a hook event when avoid/prefer chip sets change so interested
    // hooks (like re-evaluate-on-toggle) can react.
    const avoidChanged = JSON.stringify(prev.avoid) !== JSON.stringify(newGoal.avoid);
    const preferChanged = JSON.stringify(prev.prefer) !== JSON.stringify(newGoal.prefer);
    if (avoidChanged || preferChanged) {
      designerHookBus.emit('toggle_change', {
        avoidChanged,
        preferChanged,
        avoid: newGoal.avoid,
        prefer: newGoal.prefer,
      });
    }
  }

  // Persist goals on init when patient changes
  useEffect(() => {
    if (patientId && !goals[patientId]) {
      updateGoal({ ...EMPTY_GOAL, patientId, patientName });
    }
  }, [patientId, patientName]); // eslint-disable-line

  // Initialize active session
  useEffect(() => {
    const existing = Object.keys(sessions);
    if (existing.length === 0) {
      // No sessions at all — create the first one
      const id = `session-${Date.now()}`;
      const newSession: StoredSession = {
        id,
        title: 'New design',
        messages: [],
        currentSmiles: initialSmiles,
        gene: initialGene || undefined,
        variant: initialVariant || undefined,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
      setSessions((prev) => ({ ...prev, [id]: newSession }));
      setActiveId(id);
    } else if (!activeId) {
      // Sessions exist but none active — pick the most recent
      const mostRecent = existing.sort(
        (a, b) => new Date(sessions[b].updatedAt).getTime() - new Date(sessions[a].updatedAt).getTime()
      )[0];
      setActiveId(mostRecent);
    }
  }, []); // eslint-disable-line

  // Persist sessions
  useEffect(() => {
    saveSessions(sessions);
  }, [sessions]);

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [sessions, activeId]);

  const activeSession = sessions[activeId];
  const messages = activeSession?.messages || [];
  const currentSmiles = activeSession?.currentSmiles || '';

  const updateSession = useCallback((id: string, patch: Partial<StoredSession>) => {
    setSessions((prev) => {
      if (!prev[id]) return prev;
      return { ...prev, [id]: { ...prev[id], ...patch, updatedAt: new Date().toISOString() } };
    });
  }, []);

  const handleNew = useCallback(() => {
    const id = `session-${Date.now()}`;
    const newSession: StoredSession = {
      id,
      title: 'New design',
      messages: [],
      currentSmiles: '',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
    setSessions((prev) => ({ ...prev, [id]: newSession }));
    setActiveId(id);
    setInput('');
  }, []);

  const handleDelete = useCallback((id: string) => {
    setSessions((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
    if (id === activeId) {
      const remaining = Object.keys(sessions).filter((sid) => sid !== id);
      if (remaining.length > 0) setActiveId(remaining[0]);
      else handleNew();
    }
  }, [activeId, sessions, handleNew]);

  const sendMessage = useCallback(async (text: string, replaceLastUserAt?: number) => {
    // Intercept /plan <message> → route to Plan Mode BEFORE the loading guard
    // so programmatic callers can queue a plan while another stream is
    // running (e.g. from a toolbar button / voice input).
    const trimmed = text.trim();
    if (!trimmed) return;
    const firstWord = trimmed.split(/\s+/, 1)[0].toLowerCase();
    if (firstWord === '/plan') {
      const args = trimmed.replace(/^\/plan\s*/i, '').trim();
      if (args) {
        setInput('');
        void runPlanModeRef.current?.(args);
        return;
      }
      // Empty /plan — show a hint inline and return.
      setInput('');
      if (activeId) {
        const hint: DesignerMessage = {
          id: `msg-${Date.now()}-a`,
          role: 'assistant',
          blocks: [{ type: 'text', content: 'Usage: `/plan <what you want to do>`' }],
          timestamp: new Date(),
        };
        updateSession(activeId, { messages: [...messagesRef.current, hint] });
      }
      return;
    }

    // Intercept /diff <a> <b> → atom-level structural diff between two
    // iterations (1-indexed) or the working molecule (`current`).
    if (firstWord === '/diff') {
      if (!activeId) return;
      setInput('');
      const argsStr = trimmed.replace(/^\/diff\s*/i, '').trim();
      void runDiffRef.current?.(argsStr, text);
      return;
    }

    // Intercept /review [pharma|safety|synthesis|novelty|all] → run subagent
    // reviewers in parallel against the current molecule and render reports.
    if (firstWord === '/review') {
      if (!activeId) return;
      const rest = trimmed.replace(/^\/review\s*/i, '').trim().toLowerCase();
      if (!currentSmiles) {
        setInput('');
        const userMsg: DesignerMessage = {
          id: `msg-${Date.now()}-u`,
          role: 'user',
          content: text,
          timestamp: new Date(),
        };
        const hint: DesignerMessage = {
          id: `msg-${Date.now()}-a`,
          role: 'assistant',
          blocks: [{ type: 'text', content: 'No current molecule to review. Set one first.' }],
          timestamp: new Date(),
        };
        updateSession(activeId, { messages: [...messagesRef.current, userMsg, hint] });
        return;
      }
      setInput('');
      void runReviewRef.current?.(rest, text);
      return;
    }

    if (loading || !activeId) return;
    setLoading(true);
    setInput('');

    const userMsg: DesignerMessage = {
      id: `msg-${Date.now()}-u`,
      role: 'user',
      content: text,
      timestamp: new Date(),
    };
    const assistantMsg: DesignerMessage = {
      id: `msg-${Date.now()}-a`,
      role: 'assistant',
      blocks: [],
      timestamp: new Date(),
    };

    // Read latest messages via ref (see messagesRef note above) so sequential
    // plan execution doesn't overwrite earlier iterations' messages.
    const liveMessages = messagesRef.current;

    let updatedMessages: DesignerMessage[];
    if (replaceLastUserAt != null) {
      // Edit mode: truncate to before that message and re-send
      updatedMessages = [...liveMessages.slice(0, replaceLastUserAt), userMsg, assistantMsg];
    } else {
      updatedMessages = [...liveMessages, userMsg, assistantMsg];
    }

    updateSession(activeId, {
      messages: updatedMessages,
      title: activeSession?.title === 'New design' ? autoTitle([userMsg]) : activeSession?.title,
    });

    const history = liveMessages.map((m) => ({ role: m.role, content: m.content || '' }));

    // Parse slash command if present
    const slash = parseSlashCommand(text);
    const explicitAction = slash ? slash.command : undefined;
    const cleanedMessage = slash
      ? (slash.args || `Run /${slash.command}`)
      : text;

    try {
      const res = await fetch('/api/designer/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: cleanedMessage,
          smiles: currentSmiles,
          gene: activeSession?.gene || '',
          variant: activeSession?.variant || '',
          history,
          goal,
          action: explicitAction,
        }),
      });

      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let textBuffer = '';
      const blocks: Block[] = [];
      let smilesUpdate = '';
      let lastMoleculeBlock: any = null;

      const updateAssistant = () => {
        setSessions((prev) => {
          if (!prev[activeId]) return prev;
          const msgs = [...prev[activeId].messages];
          const lastIdx = msgs.length - 1;
          if (lastIdx < 0 || msgs[lastIdx].role !== 'assistant') return prev;
          msgs[lastIdx] = { ...msgs[lastIdx], blocks: [...blocks] };
          return {
            ...prev,
            [activeId]: { ...prev[activeId], messages: msgs, updatedAt: new Date().toISOString() },
          };
        });
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const block = JSON.parse(line.slice(6)) as Block;

            if (block.type === 'text_delta') {
              textBuffer += String(block.content || '');
              const lastBlock = blocks[blocks.length - 1];
              if (lastBlock?.type === 'text') {
                blocks[blocks.length - 1] = { type: 'text', content: textBuffer };
              } else {
                blocks.push({ type: 'text', content: textBuffer });
              }
              updateAssistant();
            } else if (block.type === 'text_end') {
              textBuffer = '';
            } else if (block.type === 'state') {
              if (block.smiles) smilesUpdate = String(block.smiles);
            } else if (block.type === 'done') {
              // done
            } else if (block.type === 'molecule') {
              lastMoleculeBlock = block;
              blocks.push(block);
              updateAssistant();
            } else {
              blocks.push(block);
              updateAssistant();
            }
          } catch {}
        }
      }

      // Final update with new SMILES + push iteration if it changed
      if (smilesUpdate && smilesUpdate !== currentSmiles) {
        const props = (lastMoleculeBlock?.properties as any) || {};
        const admetData = props.admet || {};
        const scores: IterationScores = {
          composite: 0,
          qed: props.qed ?? 0,
          sa: props.sa_score ?? 5,
          mol_weight: props.mol_weight ?? 0,
          logp: props.logp ?? 0,
          lipinski: !!props.lipinski,
          binding_affinity: props.binding_affinity ?? undefined,
          herg: admetData.herg_inhibitor ?? undefined,
          ames: admetData.ames_mutagenicity ?? undefined,
          dili: admetData.dili_risk ?? undefined,
          bioavailability: admetData.bioavailability ?? undefined,
          bbb_penetration: admetData.bbb_penetration ?? undefined,
        };
        scores.composite = computeComposite(scores);

        const newIteration: Iteration = {
          id: `iter-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          parent_id: activeSession?.currentIterationId ?? null,
          smiles: smilesUpdate,
          source: explicitAction === 'iterate' ? 'mol2mol' : explicitAction === 'generate' ? 'generate' : 'mol2mol',
          change_description: lastMoleculeBlock?.label
            ? String(lastMoleculeBlock.label)
            : explicitAction || 'modified',
          scores,
          starred: false,
          timestamp: new Date().toISOString(),
        };

        let prevBestComposite = 0;
        setSessions((prev) => {
          const cur = prev[activeId];
          if (!cur) return prev;
          const existing = cur.iterations || [];
          const best = findBestIteration(existing);
          prevBestComposite = best?.scores?.composite ?? 0;
          const updated = evictOldIterations([...existing, newIteration]);
          return {
            ...prev,
            [activeId]: {
              ...cur,
              currentSmiles: smilesUpdate,
              iterations: updated,
              currentIterationId: newIteration.id,
              updatedAt: new Date().toISOString(),
            },
          };
        });
        // Emit hook events AFTER state is queued — handlers will read the
        // latest values they need via their own getters.
        designerHookBus.emit('iterate', {
          sessionId: activeId,
          iterationId: newIteration.id,
        });
        if ((scores.composite ?? 0) > prevBestComposite) {
          designerHookBus.emit('improve', {
            sessionId: activeId,
            iterationId: newIteration.id,
            delta: (scores.composite ?? 0) - prevBestComposite,
          });
        }
        if (
          (scores.herg !== undefined && scores.herg >= 0.5) ||
          (scores.ames !== undefined && scores.ames >= 0.5) ||
          (scores.dili !== undefined && scores.dili >= 0.5)
        ) {
          designerHookBus.emit('tox_flag', {
            sessionId: activeId,
            iterationId: newIteration.id,
            label: scores.herg && scores.herg >= 0.5
              ? 'hERG liability'
              : scores.ames && scores.ames >= 0.5
              ? 'AMES mutagenicity'
              : 'DILI risk',
          });
        }
      } else if (smilesUpdate) {
        updateSession(activeId, { currentSmiles: smilesUpdate });
      }
    } catch (err) {
      blocksError(activeId, String(err));
    } finally {
      setLoading(false);
    }
  }, [activeId, messages, currentSmiles, activeSession, loading, updateSession, goal]);

  function blocksError(id: string, err: string) {
    setSessions((prev) => {
      if (!prev[id]) return prev;
      const msgs = [...prev[id].messages];
      const lastIdx = msgs.length - 1;
      if (lastIdx >= 0 && msgs[lastIdx].role === 'assistant') {
        msgs[lastIdx] = { ...msgs[lastIdx], blocks: [{ type: 'text', content: `Error: ${err}` }] };
      }
      return { ...prev, [id]: { ...prev[id], messages: msgs } };
    });
  }

  const handleEditMessage = useCallback((msgId: string, newContent: string) => {
    const idx = messages.findIndex((m) => m.id === msgId);
    if (idx < 0) return;
    sendMessage(newContent, idx);
  }, [messages, sendMessage]);

  const handleSketcherChange = useCallback((smiles: string) => {
    if (smiles && smiles !== currentSmiles && activeId) {
      updateSession(activeId, { currentSmiles: smiles });
    }
  }, [currentSmiles, activeId, updateSession]);

  const handleUseMolecule = useCallback((smiles: string) => {
    if (activeId) updateSession(activeId, { currentSmiles: smiles });
  }, [activeId, updateSession]);

  // ─── Plan Mode ──────────────────────────────────────────────────────────────

  // Helper: patch a block inside an assistant message.
  const patchBlock = useCallback(
    (msgId: string, blockIdx: number, patch: Record<string, unknown>) => {
      if (!activeId) return;
      setSessions((prev) => {
        const s = prev[activeId];
        if (!s) return prev;
        const msgs = s.messages.map((m) => {
          if (m.id !== msgId || !m.blocks) return m;
          const blocks = [...m.blocks];
          if (blocks[blockIdx]) {
            blocks[blockIdx] = { ...blocks[blockIdx], ...patch };
          }
          return { ...m, blocks };
        });
        const next = { ...prev, [activeId]: { ...s, messages: msgs, updatedAt: new Date().toISOString() } };
        saveSessions(next);
        return next;
      });
    },
    [activeId],
  );

  const runPlanMode = useCallback(
    async (userText: string) => {
      if (!activeId || loading) return;
      setLoading(true);
      const userMsg: DesignerMessage = {
        id: `msg-${Date.now()}-u`,
        role: 'user',
        content: userText,
        timestamp: new Date(),
      };
      const assistantMsg: DesignerMessage = {
        id: `msg-${Date.now()}-a`,
        role: 'assistant',
        blocks: [{ type: 'tool_call', name: 'Planner', args: 'generating plan' }],
        timestamp: new Date(),
      };
      updateSession(activeId, {
        messages: [...messages, userMsg, assistantMsg],
        title: activeSession?.title === 'New design' ? autoTitle([userMsg]) : activeSession?.title,
      });
      try {
        const plan = await fetchDesignerPlan({
          message: userText,
          smiles: currentSmiles,
          goal,
        });
        if (plan.error || plan.steps.length === 0) {
          patchBlock(assistantMsg.id, 0, {
            type: 'text',
            content: `Plan generation failed: ${plan.error || 'no steps returned'}`,
          });
        } else {
          // Replace the "generating plan" placeholder with the plan block.
          if (!activeId) return;
          setSessions((prev) => {
            const s = prev[activeId];
            if (!s) return prev;
            const msgs = s.messages.map((m) =>
              m.id === assistantMsg.id
                ? {
                    ...m,
                    blocks: [
                      {
                        type: 'plan',
                        steps: plan.steps,
                        running: false,
                        currentStepId: null,
                        completedStepIds: [],
                      },
                    ],
                  }
                : m,
            );
            const next = {
              ...prev,
              [activeId]: { ...s, messages: msgs, updatedAt: new Date().toISOString() },
            };
            saveSessions(next);
            return next;
          });
        }
      } catch (e) {
        patchBlock(assistantMsg.id, 0, {
          type: 'text',
          content: `Plan error: ${String(e)}`,
        });
      } finally {
        setLoading(false);
      }
    },
    [activeId, loading, messages, activeSession, currentSmiles, goal, updateSession, patchBlock],
  );

  // Execute an approved plan sequentially. Each step is fired via the
  // sendMessage ref (so we always pick up the freshest closure after React
  // re-renders between iterations).
  const handleApprovePlan = useCallback(
    async (msgId: string, blockIdx: number, steps: PlanStep[]) => {
      if (steps.length === 0) return;
      patchBlock(msgId, blockIdx, { running: true, completedStepIds: [] });
      const completed: string[] = [];
      try {
        for (const step of steps) {
          patchBlock(msgId, blockIdx, { currentStepId: step.id });
          const fire = sendMessageRef.current;
          if (!fire) break;
          await fire(`/${step.action} ${step.description}`);
          completed.push(step.id);
          patchBlock(msgId, blockIdx, { completedStepIds: [...completed] });
        }
      } finally {
        // Always clear running state even if a step threw, so the card never
        // becomes a dead zombie.
        patchBlock(msgId, blockIdx, { running: false, currentStepId: null });
      }
    },
    [patchBlock],
  );

  const handleCancelPlan = useCallback(
    (msgId: string, blockIdx: number) => {
      patchBlock(msgId, blockIdx, {
        type: 'text',
        content: 'Plan cancelled.',
      });
    },
    [patchBlock],
  );

  // ─── Review subagents ───────────────────────────────────────────────────────

  const runReview = useCallback(
    async (subArg: string, rawUserText: string) => {
      if (!activeId || !currentSmiles) return;
      // Parse sub-argument: empty or "all" → all four; otherwise comma/space
      // list of reviewer names.
      const VALID = ['pharma', 'safety', 'synthesis', 'novelty'];
      let reviewers: string[] | undefined;
      if (subArg && subArg !== 'all') {
        reviewers = subArg
          .split(/[\s,]+/)
          .map((s) => s.trim())
          .filter((s) => VALID.includes(s));
        if (reviewers.length === 0) reviewers = undefined;
      }
      const userMsg: DesignerMessage = {
        id: `msg-${Date.now()}-u`,
        role: 'user',
        content: rawUserText,
        timestamp: new Date(),
      };
      const assistantMsg: DesignerMessage = {
        id: `msg-${Date.now()}-a`,
        role: 'assistant',
        blocks: [{ type: 'tool_call', name: 'Reviewers', args: (reviewers || VALID).join(', ') }],
        timestamp: new Date(),
      };
      updateSession(activeId, {
        messages: [...messagesRef.current, userMsg, assistantMsg],
      });
      try {
        const res = await fetchDesignerReview({
          smiles: currentSmiles,
          reviewers,
          goal,
        });
        if (res.error || res.reports.length === 0) {
          patchBlock(assistantMsg.id, 0, {
            type: 'text',
            content: `Review failed: ${res.error || 'no reports'}`,
          });
        } else {
          // Replace placeholder with the review block.
          if (!activeId) return;
          setSessions((prev) => {
            const s = prev[activeId];
            if (!s) return prev;
            const msgs = s.messages.map((m) =>
              m.id === assistantMsg.id
                ? { ...m, blocks: [{ type: 'review', reports: res.reports }] }
                : m,
            );
            const next = {
              ...prev,
              [activeId]: { ...s, messages: msgs, updatedAt: new Date().toISOString() },
            };
            saveSessions(next);
            return next;
          });
        }
      } catch (e) {
        patchBlock(assistantMsg.id, 0, {
          type: 'text',
          content: `Review error: ${String(e)}`,
        });
      }
    },
    [activeId, currentSmiles, goal, updateSession, patchBlock],
  );

  // Derived: iteration list. Hoisted above resolveIterSmiles + runDiff
  // because those useCallbacks list `iterations` in their dep arrays — if
  // declared lower in the function body the dep evaluation hits the
  // temporal dead zone on first render and crashes the component.
  const iterations = activeSession?.iterations || [];

  // Resolve an iteration reference token into a SMILES string. Accepts
  // 1-indexed numbers ("1".."N"), "current", or "prev".
  const resolveIterSmiles = useCallback(
    (token: string): { smiles: string; label: string } | null => {
      const tok = token.trim().toLowerCase();
      if (!tok || tok === 'current') {
        if (!currentSmiles) return null;
        return { smiles: currentSmiles, label: 'Current' };
      }
      if (tok === 'prev') {
        if (iterations.length < 2) return null;
        const idx = Math.max(0, iterations.length - 2);
        return { smiles: iterations[idx].smiles, label: `Iteration ${idx + 1}` };
      }
      const n = Number.parseInt(tok, 10);
      if (Number.isFinite(n) && n >= 1 && n <= iterations.length) {
        return { smiles: iterations[n - 1].smiles, label: `Iteration ${n}` };
      }
      return null;
    },
    [currentSmiles, iterations],
  );

  const runDiff = useCallback(
    async (argsStr: string, rawUserText: string) => {
      if (!activeId) return;
      const parts = argsStr.split(/\s+/).filter(Boolean);
      const tokA = parts[0] || 'prev';
      const tokB = parts[1] || 'current';
      const a = resolveIterSmiles(tokA);
      const b = resolveIterSmiles(tokB);

      const userMsg: DesignerMessage = {
        id: `msg-${Date.now()}-u`,
        role: 'user',
        content: rawUserText,
        timestamp: new Date(),
      };
      if (!a || !b) {
        const hint: DesignerMessage = {
          id: `msg-${Date.now()}-a`,
          role: 'assistant',
          blocks: [{
            type: 'text',
            content: 'Usage: `/diff <a> <b>` where each arg is an iteration number (1-indexed), `current`, or `prev`.',
          }],
          timestamp: new Date(),
        };
        updateSession(activeId, { messages: [...messagesRef.current, userMsg, hint] });
        return;
      }
      const assistantMsg: DesignerMessage = {
        id: `msg-${Date.now()}-a`,
        role: 'assistant',
        blocks: [{ type: 'tool_call', name: 'Diff', args: `${a.label} → ${b.label}` }],
        timestamp: new Date(),
      };
      updateSession(activeId, {
        messages: [...messagesRef.current, userMsg, assistantMsg],
      });
      try {
        const res = await fetchMolDiff({ smiles_a: a.smiles, smiles_b: b.smiles });
        if (res.error || !res.svg_a || !res.svg_b) {
          patchBlock(assistantMsg.id, 0, {
            type: 'text',
            content: `Diff failed: ${res.error || 'no output'}`,
          });
        } else {
          if (!activeId) return;
          setSessions((prev) => {
            const s = prev[activeId];
            if (!s) return prev;
            const msgs = s.messages.map((m) =>
              m.id === assistantMsg.id
                ? {
                    ...m,
                    blocks: [{
                      type: 'diff',
                      svgA: res.svg_a,
                      svgB: res.svg_b,
                      sharedAtoms: res.shared_atoms || 0,
                      removedAtoms: res.removed_atoms || 0,
                      addedAtoms: res.added_atoms || 0,
                      labelA: a.label,
                      labelB: b.label,
                    }],
                  }
                : m,
            );
            const next = {
              ...prev,
              [activeId]: { ...s, messages: msgs, updatedAt: new Date().toISOString() },
            };
            saveSessions(next);
            return next;
          });
        }
      } catch (e) {
        patchBlock(assistantMsg.id, 0, {
          type: 'text',
          content: `Diff error: ${String(e)}`,
        });
      }
    },
    [activeId, resolveIterSmiles, updateSession, patchBlock],
  );

  // Keep refs fresh for sequential plan execution.
  useEffect(() => {
    runPlanModeRef.current = runPlanMode;
  }, [runPlanMode]);
  useEffect(() => {
    runReviewRef.current = runReview;
  }, [runReview]);
  useEffect(() => {
    runDiffRef.current = runDiff;
  }, [runDiff]);
  useEffect(() => {
    sendMessageRef.current = sendMessage;
  }, [sendMessage]);
  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  // Install designer hook handlers once on mount. Handlers are gated by the
  // per-user enabled map read from localStorage at event time (not at
  // install), so toggling a hook in the panel takes effect immediately.
  useEffect(() => {
    const unsubs: Array<() => void> = [];

    const isEnabled = (id: string): boolean => {
      const map = loadEnabledHooks();
      return map[id] ?? false;
    };

    unsubs.push(
      designerHookBus.on('iterate', (evt: HookEvent) => {
        if (!isEnabled('auto_score_on_iterate')) return;
        // The iterate event fires after scoring has already happened in the
        // stream handler, so this hook is currently a no-op informational
        // acknowledgement. It exists so power users can chain on-iterate
        // reactions once we add a non-scoring iterate path.
        // eslint-disable-next-line no-console
        console.debug('[hook] auto_score_on_iterate', evt.data);
      }),
    );

    unsubs.push(
      designerHookBus.on('improve', (evt: HookEvent) => {
        if (!isEnabled('save_on_improve')) return;
        const iterId = evt.data.iterationId as string | undefined;
        const session = evt.data.sessionId as string | undefined;
        if (!iterId || !session) return;
        setSessions((prev) => {
          const s = prev[session];
          if (!s?.iterations) return prev;
          const iters = s.iterations.map((it) =>
            it.id === iterId ? { ...it, starred: true } : it,
          );
          return { ...prev, [session]: { ...s, iterations: iters } };
        });
      }),
    );

    unsubs.push(
      designerHookBus.on('tox_flag', (evt: HookEvent) => {
        if (!isEnabled('warn_on_tox_flag')) return;
        const label = String(evt.data.label || 'Toxicity flag');
        toast(`Safety alert: ${label}`, 'error');
      }),
    );

    unsubs.push(
      designerHookBus.on('toggle_change', (evt: HookEvent) => {
        if (!isEnabled('reevaluate_on_toggle_change')) return;
        // Fire a /score on the current molecule via the sendMessage ref.
        const fire = sendMessageRef.current;
        if (fire) void fire('/score');
      }),
    );

    return () => {
      unsubs.forEach((u) => u());
    };
  }, []);

  // Clear any plan blocks that were left in `running: true` from a previous
  // session (tab close mid-execution) so the user isn't stuck with a dead
  // card. Runs once per activeId change.
  useEffect(() => {
    if (!activeId) return;
    setSessions((prev) => {
      const s = prev[activeId];
      if (!s) return prev;
      let changed = false;
      const msgs = s.messages.map((m) => {
        if (!m.blocks) return m;
        const newBlocks = m.blocks.map((b) => {
          if (b.type === 'plan' && b.running) {
            changed = true;
            return { ...b, running: false, currentStepId: null };
          }
          return b;
        });
        return changed ? { ...m, blocks: newBlocks } : m;
      });
      if (!changed) return prev;
      return { ...prev, [activeId]: { ...s, messages: msgs } };
    });
  }, [activeId]);

  // Compute derived state for the new components (iterations was hoisted
  // above resolveIterSmiles to avoid a temporal dead zone in its dep array).
  const currentIteration = activeSession?.currentIterationId
    ? iterations.find((i) => i.id === activeSession.currentIterationId) || null
    : null;
  const currentScores = currentIteration?.scores;
  const goalCheck = currentScores ? computeGoalCheck(goal, currentScores) : null;
  const currentIterationIndex = currentIteration ? iterations.findIndex((i) => i.id === currentIteration.id) : -1;
  const previousIteration = currentIterationIndex > 0 ? iterations[currentIterationIndex - 1] : null;
  const scoreDelta = currentIteration ? computeScoreDelta(currentIteration, previousIteration) : { delta: 0, direction: 'flat' as const };

  // Slash command handler — used by both quick action buttons and input parser
  const handleSlashCommand = useCallback((cmd: string) => {
    sendMessage(cmd);
  }, [sendMessage]);

  // Revert to a previous iteration
  const handleRevertIteration = useCallback((iterId: string) => {
    if (!activeId) return;
    const iter = iterations.find((i) => i.id === iterId);
    if (!iter) return;
    setSessions((prev) => {
      const cur = prev[activeId];
      if (!cur) return prev;
      return {
        ...prev,
        [activeId]: {
          ...cur,
          currentSmiles: iter.smiles,
          currentIterationId: iter.id,
          updatedAt: new Date().toISOString(),
        },
      };
    });
  }, [activeId, iterations]);

  const handleSelectIteration = useCallback((iterId: string) => {
    handleRevertIteration(iterId);
  }, [handleRevertIteration]);

  // Save current molecule + iteration history to a project
  const handleSaveToProject = useCallback(async () => {
    if (!currentIteration || iterations.length === 0) return;
    try {
      const projectName = `Designer: ${activeSession?.title || 'Molecule'} (${new Date().toLocaleDateString()})`;
      const project = await createProject({
        name: projectName,
        description: `Iterative design with ${iterations.length} iterations. Best score: ${findBestIteration(iterations)?.scores.composite.toFixed(3)}.`,
      } as any);
      // Save current molecule + metadata
      await saveProjectMolecule((project as any).id, {
        smiles: currentIteration.smiles,
        name: currentIteration.id,
        properties: {
          composite: currentIteration.scores.composite,
          qed: currentIteration.scores.qed,
          mol_weight: currentIteration.scores.mol_weight,
          logp: currentIteration.scores.logp,
        },
        notes: JSON.stringify({
          goal,
          iterations: iterations.map((i) => ({
            id: i.id,
            smiles: i.smiles,
            source: i.source,
            change: i.change_description,
            scores: i.scores,
            timestamp: i.timestamp,
          })),
        }),
      } as any);
      setSavedNotice(`Saved to project: ${projectName}`);
      setTimeout(() => setSavedNotice(''), 4000);
    } catch (err) {
      console.error('Save failed:', err);
      setSavedNotice('Save failed — see console');
      setTimeout(() => setSavedNotice(''), 4000);
    }
  }, [currentIteration, iterations, activeSession, goal]);

  // Wire /save command to project save
  const handleInputSlashCommand = useCallback((text: string) => {
    const slash = parseSlashCommand(text);
    if (slash?.command === 'save') {
      handleSaveToProject();
      return true;
    }
    return false;
  }, [handleSaveToProject]);

  const suggestionChips = currentSmiles
    ? ['Score this molecule', 'Make it more drug-like', 'Generate 3 variants', 'Check ADMET safety']
    : [
        `Design a molecule for ${activeSession?.gene || 'TP53'}`,
        'Create a kinase inhibitor with good oral bioavailability',
        'Start with a simple scaffold',
        'Something that crosses the blood-brain barrier',
      ];

  return (
    <div className="flex h-full w-full overflow-hidden">
      {/* History */}
      <HistoryPanel
        sessions={sessions}
        activeId={activeId}
        onSelect={setActiveId}
        onNew={handleNew}
        onDelete={handleDelete}
      />

      {/* Main chat area */}
      <div className="flex flex-col flex-1 min-w-0 min-h-0 bg-white border-l border-gray-100 overflow-hidden">
        {/* Header */}
        <div className="border-b border-gray-200 px-3 md:px-6 py-2 md:py-3 flex items-center justify-between shrink-0 gap-2">
          <div className="flex items-center gap-2 md:gap-3 min-w-0">
            {currentSmiles && (
              <img
                src={getMolSvgUrl(currentSmiles, 40, 40)}
                alt=""
                className="w-8 h-8 md:w-9 md:h-9 rounded-lg bg-white border border-gray-200 shrink-0"
              />
            )}
            <div className="min-w-0">
              <h1
                className="text-sm md:text-base font-semibold text-gray-900 truncate"
                title={activeSession?.title || 'Molecule Designer'}
              >
                {activeSession?.title || 'Molecule Designer'}
              </h1>
              <p className="text-xs text-gray-500 truncate hidden sm:block">
                {activeSession?.gene && activeSession?.variant
                  ? `${activeSession.gene} ${activeSession.variant}`
                  : 'Design molecules through conversation'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 md:gap-2 shrink-0">
            {currentSmiles && (
              <button
                onClick={() => navigator.clipboard.writeText(currentSmiles)}
                className="text-xs px-2 md:px-3 py-1 md:py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-700 transition-colors"
              >
                <span className="hidden sm:inline">Copy SMILES</span>
                <span className="sm:hidden">Copy</span>
              </button>
            )}
            <button
              onClick={() => setHistoryCollapsed(!historyCollapsed)}
              className={`hidden md:block px-3 py-1.5 text-xs rounded-lg transition-colors ${
                historyCollapsed
                  ? 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  : 'bg-blue-50 text-blue-700 border border-blue-200'
              }`}
              data-testid="toggle-history"
            >
              {historyCollapsed ? 'Show History' : 'Hide History'}
            </button>
            <button
              onClick={() => setSketcherCollapsed(!sketcherCollapsed)}
              className={`hidden md:block px-3 py-1.5 text-xs rounded-lg transition-colors ${
                sketcherCollapsed
                  ? 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
              }`}
            >
              {sketcherCollapsed ? 'Show Sketcher' : 'Hide Sketcher'}
            </button>
            <button
              onClick={() => setHooksPanelOpen(!hooksPanelOpen)}
              className={`px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg transition-colors ${
                hooksPanelOpen
                  ? 'bg-blue-50 text-blue-700 border border-blue-200'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}
              aria-pressed={hooksPanelOpen}
              data-testid="toggle-hooks"
            >
              Hooks
            </button>
            <RunningJobsPanel />
          </div>
        </div>

        <HooksPanel open={hooksPanelOpen} onClose={() => setHooksPanelOpen(false)} />

        {savedNotice && (
          <div className="px-4 py-2 bg-emerald-50 border-b border-emerald-200 text-xs text-emerald-700 shrink-0">
            {savedNotice}
          </div>
        )}

        {/* Goal Builder */}
        <GoalBuilder
          goal={goal}
          onChange={updateGoal}
          goalCheck={goalCheck}
          collapsed={goalCollapsed}
          onToggleCollapse={() => setGoalCollapsed(!goalCollapsed)}
          onPickStarter={(starter) => {
            if (activeId) {
              // Clear iteration state so goalCheck / score panel don't show
              // stale numbers from the previous molecule.
              updateSession(activeId, {
                currentSmiles: starter.smiles,
                currentIterationId: undefined,
              });
              setSavedNotice(`Started from ${starter.name} — run /score to evaluate`);
              setTimeout(() => setSavedNotice(''), 3500);
            }
          }}
        />

        {/* Working Molecule Card + RDKit-grounded facts panel */}
        {currentSmiles && (
          <div className="space-y-2">
            <WorkingMoleculeCard
              smiles={currentSmiles}
              iteration={currentIteration}
              goalCheck={goalCheck}
              scoreDelta={scoreDelta}
              onSlashCommand={handleSlashCommand}
              onClear={() => updateSession(activeId, { currentSmiles: '', currentIterationId: undefined })}
              hasIterations={iterations.length > 0}
            />
            <div className="px-4">
              <ChemFactsPanel smiles={currentSmiles} />
            </div>
          </div>
        )}

        {/* Body: messages + sketcher */}
        <div className="flex flex-1 min-h-0 overflow-hidden">
          {/* Messages */}
          <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
            <div className="flex-1 overflow-y-auto px-6 py-4">
              {messages.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-center max-w-md mx-auto">
                  <div className="w-16 h-16 rounded-2xl bg-emerald-50 border border-emerald-200 flex items-center justify-center mb-4">
                    <svg className="w-9 h-9 text-emerald-600" fill="none" viewBox="0 0 36 36" stroke="currentColor" strokeWidth={1.8}>
                      {/* Benzene ring with substituent */}
                      <circle cx="18" cy="18" r="9" />
                      <circle cx="18" cy="18" r="6" strokeDasharray="2 2" />
                      <circle cx="9" cy="18" r="2" fill="currentColor" stroke="none" />
                      <circle cx="27" cy="18" r="2" fill="currentColor" stroke="none" />
                      <circle cx="18" cy="9" r="2" fill="currentColor" stroke="none" />
                      <circle cx="18" cy="27" r="2" fill="currentColor" stroke="none" />
                    </svg>
                  </div>
                  <h2 className="text-xl font-semibold text-gray-900 mb-2">Molecule Designer</h2>
                  <p className="text-sm text-gray-500 mb-6">
                    Design drug candidates through conversation. Generate, score, dock, and iterate.
                  </p>
                </div>
              ) : (
                <div className="max-w-3xl mx-auto">
                  {messages.map((msg) => (
                    <MessageBubble
                      key={msg.id}
                      msg={msg}
                      onEdit={handleEditMessage}
                      onUseMolecule={handleUseMolecule}
                      onApprovePlan={handleApprovePlan}
                      onCancelPlan={handleCancelPlan}
                    />
                  ))}
                  {loading && (
                    <div className="flex gap-1 items-center text-xs text-gray-400 px-4 py-2">
                      <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                      <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                      <span className="w-1.5 h-1.5 bg-gray-300 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </div>
                  )}
                  <div ref={bottomRef} />
                </div>
              )}
            </div>

            {/* Suggestion chips (when empty or after each turn) */}
            {!loading && messages.length === 0 && (
              <div className="px-6 pb-2">
                <div className="max-w-3xl mx-auto flex flex-wrap gap-2 justify-center">
                  {suggestionChips.map((s) => (
                    <button
                      key={s}
                      onClick={() => sendMessage(s)}
                      className="text-xs px-3 py-1.5 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-600 transition-colors"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Input */}
            <div className="border-t border-gray-200 p-4 shrink-0 bg-white">
              <div className="max-w-3xl mx-auto">
                <div className="flex items-end gap-2 bg-gray-50 border border-gray-200 rounded-2xl p-2 focus-within:border-emerald-400 transition-colors">
                  <textarea
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        if (handleInputSlashCommand(input)) {
                          setInput('');
                          return;
                        }
                        sendMessage(input);
                      }
                    }}
                    placeholder={
                      currentSmiles
                        ? 'Modify, score, dock, or iterate...'
                        : 'Describe what you need...'
                    }
                    rows={1}
                    className="flex-1 bg-transparent border-0 resize-none px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none max-h-32"
                    disabled={loading}
                  />
                  <button
                    onClick={() => {
                      if (handleInputSlashCommand(input)) { setInput(''); return; }
                      sendMessage(input);
                    }}
                    disabled={loading || !input.trim()}
                    className="p-2.5 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 disabled:cursor-not-allowed text-white rounded-xl transition-colors shrink-0"
                    aria-label="Send message"
                  >
                    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
                    </svg>
                  </button>
                </div>
                <p className="text-[10px] text-gray-400 text-center mt-2">
                  Shift+Enter for newline · Hover a message to edit
                </p>
              </div>
            </div>
          </div>

          {/* Iteration History panel */}
          {!historyCollapsed && (
            <IterationHistory
              iterations={iterations}
              currentIterationId={activeSession?.currentIterationId || null}
              onSelect={handleSelectIteration}
              onRevert={handleRevertIteration}
            />
          )}

          {/* Sketcher panel — wider when shown */}
          {!sketcherCollapsed && (
            <div className="hidden md:flex w-[520px] shrink-0 border-l border-gray-200 flex-col bg-white">
              <div className="px-4 py-3 border-b border-gray-200 shrink-0">
                <p className="text-xs font-mono text-gray-500 uppercase tracking-wider">Molecule Sketcher</p>
                <p className="text-[10px] text-gray-400 mt-0.5">
                  Draw to update — chat and sketcher stay in sync
                </p>
              </div>
              <div className="flex-1 min-h-0">
                <JsmeSketcher smiles={currentSmiles} onChange={handleSketcherChange} />
              </div>
              {currentSmiles && (
                <div className="px-4 py-2 border-t border-gray-200 shrink-0 bg-gray-50">
                  <p className="text-[10px] font-mono text-gray-400 truncate">{currentSmiles}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
