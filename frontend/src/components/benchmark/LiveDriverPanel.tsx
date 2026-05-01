import { useEffect, useRef, useState } from 'react';

interface DriverEvent {
  event: string;
  ts?: string;
  [key: string]: unknown;
}

interface Props {
  sessionId: string | null;
  streamUrl: string | null;
  onClose: () => void;
}

const TERMINAL_EVENTS = new Set([
  'stream.end',
  'snapshot.restored',
  'session.end',
  'error',
]);

function eventColor(name: string): string {
  if (name.startsWith('claude.')) return 'text-purple-700 bg-purple-50 border-purple-200';
  if (name.includes('snapshot')) return 'text-blue-700 bg-blue-50 border-blue-200';
  if (name === 'baseline' || name === 'post_change' || name === 'delta') {
    return 'text-amber-700 bg-amber-50 border-amber-200';
  }
  if (name === 'error') return 'text-orange-700 bg-orange-50 border-orange-200';
  if (name === 'session.start' || name === 'stream.end') {
    return 'text-gray-700 bg-gray-50 border-gray-200';
  }
  return 'text-gray-600 bg-white border-gray-100';
}

function formatPayload(evt: DriverEvent): string {
  const drop = new Set(['event', 'ts', 'data']);
  const parts: string[] = [];
  for (const [k, v] of Object.entries(evt)) {
    if (drop.has(k)) continue;
    if (v == null) continue;
    if (typeof v === 'object') {
      parts.push(`${k}=…`);
    } else if (typeof v === 'number') {
      parts.push(`${k}=${v}`);
    } else if (typeof v === 'string' && v.length > 60) {
      parts.push(`${k}=${v.slice(0, 60)}…`);
    } else {
      parts.push(`${k}=${v}`);
    }
  }
  return parts.join(' ');
}

// LiveDriverPanel — opens an EventSource against the backend's
// /api/benchmark/driver/stream/{session_id} SSE endpoint and renders
// every event as a styled row. Auto-scrolls to bottom unless the user
// has scrolled up. Closes the source on terminal event or unmount.
export function LiveDriverPanel({ sessionId, streamUrl, onClose }: Props) {
  const [events, setEvents] = useState<DriverEvent[]>([]);
  const [status, setStatus] = useState<'connecting' | 'open' | 'closed' | 'error'>('connecting');
  const sourceRef = useRef<EventSource | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const followRef = useRef(true);

  useEffect(() => {
    if (!streamUrl) return;
    setEvents([]);
    setStatus('connecting');

    const src = new EventSource(streamUrl);
    sourceRef.current = src;

    src.onopen = () => setStatus('open');
    src.onerror = () => {
      setStatus('error');
    };

    // Helper that handles both named events and the default `message` event.
    const handle = (e: MessageEvent) => {
      if (!e.data) return;
      try {
        const parsed = JSON.parse(e.data) as DriverEvent;
        const evtName = parsed.event || (e.type !== 'message' ? e.type : 'log');
        const evt = { ...parsed, event: evtName };
        setEvents((prev) => [...prev, evt]);
        if (TERMINAL_EVENTS.has(evtName)) {
          src.close();
          setStatus('closed');
        }
      } catch {
        /* ignore parse errors */
      }
    };

    const eventNames = [
      'session.start', 'session.end', 'snapshot.taken', 'snapshot.restored',
      'baseline', 'post_change', 'delta', 'prompt.built',
      'claude.spawn', 'claude.stream', 'claude.done', 'claude.raw',
      'implementation.done', 'suite.start', 'suite.done',
      'backend.unreachable', 'signal', 'error', 'stream.end', 'log',
    ];
    eventNames.forEach((name) => src.addEventListener(name, handle as EventListener));
    src.onmessage = handle;

    return () => {
      src.close();
      sourceRef.current = null;
    };
  }, [streamUrl]);

  // Auto-scroll if the user is following the tail
  useEffect(() => {
    if (followRef.current && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [events]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
    followRef.current = atBottom;
  };

  if (!sessionId) return null;

  return (
    <div
      className="fixed inset-x-4 bottom-4 lg:inset-auto lg:right-4 lg:bottom-4 lg:w-[480px] z-40 bg-white border border-gray-200 rounded-lg shadow-2xl flex flex-col max-h-[60vh]"
      role="region"
      aria-label="Live driver session"
      data-testid="live-driver-panel"
    >
      <div className="px-3 py-2 border-b border-gray-200 flex items-center justify-between">
        <div className="flex items-center gap-2 min-w-0">
          <span
            className={`inline-block w-2 h-2 rounded-full ${
              status === 'open' ? 'bg-blue-500 animate-pulse' :
              status === 'connecting' ? 'bg-amber-500' :
              status === 'closed' ? 'bg-gray-400' :
              'bg-orange-500'
            }`}
            aria-label={`stream ${status}`}
          />
          <h2 className="text-xs font-semibold text-gray-700 truncate">
            Live driver · {sessionId}
          </h2>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-[10px] text-gray-500 font-mono" data-testid="event-count">
            {events.length} events
          </span>
          <button
            type="button"
            onClick={onClose}
            className="text-gray-400 hover:text-gray-700 text-sm"
            aria-label="Close live panel"
          >
            ✕
          </button>
        </div>
      </div>
      <div
        ref={scrollRef}
        onScroll={onScroll}
        className="flex-1 overflow-y-auto p-2 space-y-1 font-mono text-[11px]"
        data-testid="live-events"
      >
        {events.length === 0 && (
          <p className="text-gray-400 italic text-center py-4">
            Waiting for first event…
          </p>
        )}
        {events.map((evt, i) => (
          <div
            key={i}
            className={`flex items-start gap-1.5 px-2 py-1 rounded border ${eventColor(evt.event)}`}
          >
            <span className="font-semibold shrink-0 min-w-[110px]">{evt.event}</span>
            <span className="text-gray-700 truncate">{formatPayload(evt)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
