import { useState, useCallback, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChatContainer } from '../components/chat/ChatContainer';
import type { ChatMessage } from '../components/chat/ChatContainer';
import { ChatInput } from '../components/chat/ChatInput';
import { VoiceMode } from '../components/chat/VoiceMode';
import { useRuns } from '../hooks/useRuns';
import { startPipeline, chatV2, chatV3Stream, chatUpload, listPatients, getPatient } from '../api/client';
import type { Patient } from '../api/client';

// ─── Storage ──────────────────────────────────────────────────────────────────

const CONVERSATIONS_KEY = 'helix_conversations';

interface StoredConversation {
  id: string;
  title: string;
  messages: ChatMessage[];
  patientId?: string;
  createdAt: string;
  updatedAt: string;
}

type ConvMap = Record<string, StoredConversation>;

function loadConvs(): ConvMap {
  try {
    const raw = localStorage.getItem(CONVERSATIONS_KEY);
    if (!raw) return {};
    const m = JSON.parse(raw) as ConvMap;
    for (const c of Object.values(m)) {
      c.messages = c.messages.map((msg) => ({ ...msg, timestamp: new Date(msg.timestamp) }));
    }
    return m;
  } catch { return {}; }
}

function saveConvs(m: ConvMap) {
  try { localStorage.setItem(CONVERSATIONS_KEY, JSON.stringify(m)); } catch {}
}

function autoTitle(msgs: ChatMessage[]): string {
  const first = msgs.find((m) => m.role === 'user');
  if (!first?.content) return 'New conversation';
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
  convs, activeId, currentPatientId, currentPatientName, onSelect, onNew, onDelete, onSwitchPatient,
}: {
  convs: ConvMap; activeId: string;
  currentPatientId?: string;
  currentPatientName?: string;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onSwitchPatient: () => void;
}) {
  // Filter conversations by patient context:
  // - If on patient route → show only that patient's conversations
  // - If on global route → show only global (no patient) conversations
  const filtered = Object.values(convs).filter((c) => {
    if (currentPatientId) return c.patientId === currentPatientId;
    return !c.patientId;
  });
  const sorted = filtered.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime());
  const groups: Record<string, StoredConversation[]> = {};
  for (const c of sorted) {
    const g = dateGroup(c.updatedAt);
    (groups[g] ??= []).push(c);
  }

  return (
    <div className="hidden md:flex w-64 shrink-0 border-r border-gray-200 bg-white flex-col h-full print:hidden">
      {/* Patient context indicator */}
      {currentPatientId && (
        <div className="px-3 py-2 border-b border-gray-100 bg-blue-50/50">
          <div className="flex items-center gap-2">
            <svg className="w-3.5 h-3.5 text-blue-600 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
            </svg>
            <span className="text-xs font-medium text-blue-900 truncate flex-1">
              {currentPatientName || 'Patient context'}
            </span>
            <button
              onClick={onSwitchPatient}
              className="text-[10px] text-blue-600 hover:text-blue-800 underline shrink-0"
              title="Exit patient context"
            >
              Exit
            </button>
          </div>
        </div>
      )}

      {/* New chat */}
      <div className="p-3 border-b border-gray-100 flex flex-col gap-2">
        <button
          onClick={onNew}
          className="flex items-center justify-center gap-2 w-full px-3 py-2.5 text-sm font-medium text-gray-700 bg-gray-50 hover:bg-gray-100 border border-gray-200 rounded-xl transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          New Chat
        </button>
        {!currentPatientId && (
          <button
            onClick={onSwitchPatient}
            className="flex items-center justify-center gap-2 w-full px-3 py-2 text-xs font-medium text-gray-500 hover:text-gray-700 hover:bg-gray-50 rounded-lg transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0" />
            </svg>
            Talk about a patient
          </button>
        )}
      </div>

      {/* List */}
      <div className="flex-1 overflow-y-auto">
        {sorted.length === 0 && (
          <p className="px-4 py-8 text-xs text-gray-400 text-center">
            {currentPatientId ? 'No conversations for this patient yet' : 'Start a conversation'}
          </p>
        )}
        {['Today', 'Yesterday', 'Previous 7 days', 'Older'].filter((g) => groups[g]?.length).map((group) => (
          <div key={group} className="mt-1">
            <div className="px-4 py-2 text-[10px] font-medium uppercase tracking-wider text-gray-400">{group}</div>
            {groups[group].map((conv) => (
              <div
                key={conv.id}
                onClick={() => onSelect(conv.id)}
                role="button"
                tabIndex={0}
                className={`group w-full text-left px-4 py-2 text-[13px] truncate flex items-center gap-2 transition-colors cursor-pointer ${
                  conv.id === activeId
                    ? 'bg-emerald-50 text-emerald-800 font-medium'
                    : 'text-gray-600 hover:bg-gray-50'
                }`}
              >
                <svg className={`w-3.5 h-3.5 shrink-0 ${conv.id === activeId ? 'text-emerald-500' : 'text-gray-300'}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M7.5 8.25h9m-9 3H12m-9.75 1.51c0 1.6 1.123 2.994 2.707 3.227 1.129.166 2.27.293 3.423.379.35.026.67.21.865.501L12 21l2.755-4.133a1.14 1.14 0 01.865-.501 48.172 48.172 0 003.423-.379c1.584-.233 2.707-1.626 2.707-3.228V6.741c0-1.602-1.123-2.995-2.707-3.228A48.394 48.394 0 0012 3c-2.392 0-4.744.175-7.043.513C3.373 3.746 2.25 5.14 2.25 6.741v6.018z" />
                </svg>
                <span className="truncate flex-1">{conv.title}</span>
                <button
                  onClick={(e) => { e.stopPropagation(); onDelete(conv.id); }}
                  className="opacity-0 group-hover:opacity-100 p-0.5 text-gray-300 hover:text-red-500 transition-all shrink-0"
                >
                  <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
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

// ─── Patient Picker Modal ─────────────────────────────────────────────────────

function PatientPickerModal({ onPick, onClose }: { onPick: (id: string) => void; onClose: () => void }) {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    listPatients()
      .then((data: any) => {
        // API may return array or {patients: [...]}
        const list: Patient[] = Array.isArray(data) ? data : (data?.patients ?? []);
        setPatients(list);
      })
      .catch(() => setPatients([]))
      .finally(() => setLoading(false));
  }, []);

  // Listen for escape key
  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose]);

  const filtered = patients.filter((p) =>
    !search || p.name.toLowerCase().includes(search.toLowerCase()) ||
    (p.mrn || '').toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl shadow-2xl w-full max-w-md max-h-[80vh] flex flex-col overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-gray-200">
          <h2 className="text-base font-semibold text-gray-900">Talk about a patient</h2>
          <p className="text-xs text-gray-500 mt-0.5">Select a patient to load their context into the chat</p>
        </div>
        <div className="px-5 py-3 border-b border-gray-100">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name or MRN..."
            className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-emerald-500"
            autoFocus
          />
        </div>
        <div className="flex-1 overflow-y-auto">
          {loading && <p className="p-4 text-sm text-gray-400 text-center">Loading...</p>}
          {!loading && filtered.length === 0 && (
            <p className="p-4 text-sm text-gray-400 text-center">No patients found</p>
          )}
          {filtered.map((p) => (
            <button
              key={p.id}
              onClick={() => onPick(String(p.id))}
              className="w-full text-left px-5 py-3 hover:bg-gray-50 border-b border-gray-100 last:border-0 flex items-center gap-3"
            >
              <div className="w-8 h-8 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center text-xs font-semibold shrink-0">
                {p.name.split(' ').map((n) => n[0]).join('').slice(0, 2).toUpperCase()}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900 truncate">{p.name}</p>
                {p.mrn && <p className="text-xs text-gray-400 font-mono">{p.mrn}</p>}
              </div>
            </button>
          ))}
        </div>
        <div className="px-5 py-3 border-t border-gray-100 text-right">
          <button
            onClick={onClose}
            className="px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100 rounded-lg"
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}


// ─── ChatPage ─────────────────────────────────────────────────────────────────

export function ChatPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const patientId = searchParams.get('patientId') ?? undefined;
  const urlConvId = searchParams.get('c');
  const { addRun } = useRuns();

  const [convs, setConvs] = useState<ConvMap>(loadConvs);

  const [activeId, setActiveId] = useState<string>(() => {
    // Pin to URL conversation only if its context matches
    if (urlConvId && convs[urlConvId]) {
      const conv = convs[urlConvId];
      const matches = patientId ? conv.patientId === patientId : !conv.patientId;
      if (matches) return urlConvId;
    }
    // Otherwise pick the most recent conversation matching current context
    const matching = Object.values(convs).filter((c) =>
      patientId ? c.patientId === patientId : !c.patientId
    );
    if (matching.length) {
      return matching.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())[0].id;
    }
    return crypto.randomUUID();
  });

  // When patient context changes, switch to a conversation in the new context
  useEffect(() => {
    const current = convs[activeId];
    const contextMatches = current
      ? (patientId ? current.patientId === patientId : !current.patientId)
      : false;
    if (!contextMatches) {
      const matching = Object.values(convs).filter((c) =>
        patientId ? c.patientId === patientId : !c.patientId
      );
      if (matching.length) {
        setActiveId(matching.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())[0].id);
      } else {
        setActiveId(crypto.randomUUID());
      }
    }
  }, [patientId]); // eslint-disable-line

  const [loading, setLoading] = useState(false);
  const messages: ChatMessage[] = convs[activeId]?.messages ?? [];
  const activeIdRef = useRef(activeId);
  activeIdRef.current = activeId;

  // Patient context: fetch name when patientId is set
  const [patientName, setPatientName] = useState<string>('');
  useEffect(() => {
    if (!patientId) { setPatientName(''); return; }
    getPatient(patientId).then((p) => setPatientName(p.name)).catch(() => setPatientName(''));
  }, [patientId]);

  // Patient picker modal
  const [pickerOpen, setPickerOpen] = useState(false);

  function handleSwitchPatient() {
    if (patientId) {
      // Exit patient context
      setSearchParams((p) => { const n = new URLSearchParams(p); n.delete('patientId'); n.delete('c'); return n; });
    } else {
      // Open picker to enter patient context
      setPickerOpen(true);
    }
  }

  function handlePickPatient(pid: string) {
    setPickerOpen(false);
    setSearchParams((p) => { const n = new URLSearchParams(p); n.set('patientId', pid); n.delete('c'); return n; });
  }

  useEffect(() => {
    const cur = searchParams.get('c');
    if (cur !== activeId) {
      setSearchParams((p) => { const n = new URLSearchParams(p); n.set('c', activeId); return n; }, { replace: true });
    }
  }, [activeId]); // eslint-disable-line

  const setMessages = useCallback((updater: ChatMessage[] | ((prev: ChatMessage[]) => ChatMessage[])) => {
    setConvs((prev) => {
      const id = activeIdRef.current;
      const cur = prev[id]?.messages ?? [];
      const next = typeof updater === 'function' ? updater(cur) : updater;
      const ex = prev[id];
      const updated: StoredConversation = {
        id,
        title: autoTitle(next),
        messages: next,
        patientId,
        createdAt: ex?.createdAt ?? new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };
      const m = { ...prev, [id]: updated };
      saveConvs(m);
      return m;
    });
  }, [patientId]);

  const appendBlocks = useCallback((blocks: unknown[]) => {
    const msg: ChatMessage = { id: crypto.randomUUID(), role: 'assistant', blocks, timestamp: new Date() };
    setMessages((prev) => [...prev, msg]);
  }, [setMessages]);

  // ── Actions ─────────────────────────────────────────────────────────────────

  const handleNew = useCallback(() => setActiveId(crypto.randomUUID()), []);

  const handleDelete = useCallback((id: string) => {
    setConvs((prev) => {
      const next = { ...prev };
      delete next[id];
      saveConvs(next);
      return next;
    });
    setActiveId((prev) => prev === id ? crypto.randomUUID() : prev);
  }, []);

  const handleAction = useCallback(async (action: unknown) => {
    const act = action as Record<string, unknown>;

    // Handle discovery pipeline completion — show results inline
    if (act?.action_id === 'discovery_done' && act?.data) {
      appendBlocks([act.data as Record<string, unknown>]);
      return;
    }

    setLoading(true);
    try {
      const data = await chatV2({ message: '', conversation_id: activeIdRef.current, patient_id: patientId, action });
      appendBlocks(data.blocks);
    } catch (err) {
      appendBlocks([{ type: 'text', content: `Error: ${err}` }]);
    } finally {
      setLoading(false);
    }
  }, [patientId, appendBlocks]);

  const sendMessage = useCallback((text: string) => {
    const userMsg: ChatMessage = { id: crypto.randomUUID(), role: 'user', content: text, timestamp: new Date() };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    const aId = crypto.randomUUID();
    setMessages((prev) => [...prev, { id: aId, role: 'assistant', blocks: [], timestamp: new Date(), streaming: true }]);

    chatV3Stream(
      { message: text, conversation_id: activeIdRef.current, patient_id: patientId },
      (block) => {
        setMessages((prev) => {
          const msgs = [...prev];
          const idx = msgs.findIndex((m) => m.id === aId);
          if (idx === -1) return prev;
          const last = msgs[idx];
          const blocks = [...(last.blocks || [])];

          if (block.type === 'text_delta') {
            const lb = blocks[blocks.length - 1] as Record<string, unknown> | undefined;
            if (lb?.type === 'text') {
              blocks[blocks.length - 1] = { ...lb, content: String(lb.content ?? '') + String(block.content ?? '') };
            } else {
              blocks.push({ type: 'text', content: block.content ?? '' });
            }
          } else if (block.type !== 'text_end') {
            blocks.push(block);
          }
          msgs[idx] = { ...last, blocks };
          return msgs;
        });
      },
      () => {
        setMessages((prev) => prev.map((m) => m.id === aId ? { ...m, streaming: false } : m));
        setLoading(false);
      },
      () => {
        setMessages((prev) => prev.filter((m) => m.id !== aId));
        chatV2({ message: text, conversation_id: activeIdRef.current, patient_id: patientId })
          .then((d) => appendBlocks(d.blocks))
          .catch((err) => appendBlocks([{ type: 'text', content: `Error: ${err}` }]))
          .finally(() => setLoading(false));
      },
    );
  }, [patientId, setMessages, appendBlocks]);

  const handleUpload = useCallback(async (file: File) => {
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: 'user', content: `📎 ${file.name}`, timestamp: new Date() }]);
    setLoading(true);
    try {
      const data = await chatUpload(file, activeIdRef.current, patientId);
      appendBlocks(data.blocks);
    } catch (err) {
      appendBlocks([{ type: 'text', content: `Upload error: ${err}` }]);
    } finally {
      setLoading(false);
    }
  }, [patientId, setMessages, appendBlocks]);

  const startDiscovery = useCallback(async (gene: string, variant: string) => {
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: 'user', content: `Run drug discovery for ${gene} ${variant}`, timestamp: new Date() }]);
    setLoading(true);
    try {
      const { job_id } = await startPipeline(gene, variant);
      addRun(job_id, gene, variant);

      // Show pipeline progress INLINE in chat
      appendBlocks([
        { type: 'pipeline_progress', job_id, gene, variant },
      ]);
    } catch (err) {
      appendBlocks([{ type: 'text', content: `Error starting pipeline: ${err}` }]);
    } finally {
      setLoading(false);
    }
  }, [addRun, setMessages, appendBlocks]);

  // Check for discovery offer in last message
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
  const pendingDiscovery = lastAssistant?.tier === 'discovery_offer'
    ? (lastAssistant as ChatMessage & { discoveryOffer?: { gene: string; variant: string } }).discoveryOffer
    : null;

  // Extract last response text for voice mode
  const lastResponseText = (() => {
    if (!lastAssistant?.blocks) return null;
    const textBlocks = (lastAssistant.blocks as Array<Record<string, unknown>>).filter((b) => b.type === 'text');
    if (textBlocks.length === 0) return null;
    return String(textBlocks[textBlocks.length - 1].content ?? '');
  })();

  return (
    <div className="flex h-full w-full overflow-hidden">
      {/* History */}
      <HistoryPanel
        convs={convs}
        activeId={activeId}
        currentPatientId={patientId}
        currentPatientName={patientName}
        onSelect={setActiveId}
        onNew={handleNew}
        onDelete={handleDelete}
        onSwitchPatient={handleSwitchPatient}
      />

      {/* Patient picker modal */}
      {pickerOpen && (
        <PatientPickerModal
          onPick={handlePickPatient}
          onClose={() => setPickerOpen(false)}
        />
      )}

      {/* Chat */}
      <div className="flex flex-col flex-1 min-w-0 min-h-0 bg-white border-l border-gray-100 overflow-hidden">
        {/* Patient banner */}
        {patientId && (
          <div className="flex items-center gap-2 px-4 py-2 bg-blue-50 border-b border-blue-100 text-xs text-blue-700 shrink-0">
            <span>Patient context active</span>
            <button onClick={() => navigate(`/patients/${patientId}`)} className="ml-auto text-blue-500 hover:text-blue-700 underline">
              View patient →
            </button>
          </div>
        )}

        {/* Messages — this div MUST scroll */}
        <div className="flex-1 min-h-0 overflow-hidden">
          <ChatContainer
            messages={messages}
            loading={loading}
            onQuickAction={sendMessage}
            onAction={handleAction}
            onSend={sendMessage}
          />
        </div>

        {/* Discovery CTA */}
        {pendingDiscovery && !loading && (
          <div className="px-4 pb-2 shrink-0">
            <div className="max-w-2xl mx-auto">
              <button
                onClick={() => startDiscovery(pendingDiscovery.gene, pendingDiscovery.variant)}
                className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-xl transition-colors"
              >
                Run Drug Discovery for {pendingDiscovery.gene} {pendingDiscovery.variant} →
              </button>
            </div>
          </div>
        )}

        {/* Input — always at bottom */}
        <div className="shrink-0">
          <ChatInput onSend={sendMessage} onUpload={handleUpload} loading={loading} showSkills={messages.length === 0} />
        </div>
      </div>

      {/* Voice mode */}
      <VoiceMode
        onSend={sendMessage}
        lastResponse={lastResponseText}
        isProcessing={loading}
      />
    </div>
  );
}
