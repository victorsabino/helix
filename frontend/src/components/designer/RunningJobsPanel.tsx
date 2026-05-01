import { useEffect, useRef, useState } from 'react';
import {
  listDesignerJobs,
  cancelDesignerJob,
  type JobInfo,
} from '../../api/designer';
import { toast } from '../ui/Toast';

// Polling panel for background jobs. Polls every 2s while there's at least
// one pending/running job; backs off to 15s when all jobs are terminal.
// Fires a single toast when a job transitions to done/error — pre-existing
// terminal jobs seen on first mount are seeded silently so users returning
// to the page don't get a burst of stale toasts.
export function RunningJobsPanel() {
  const [jobs, setJobs] = useState<JobInfo[]>([]);
  const [open, setOpen] = useState(false);
  const knownTerminalRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let firstPoll = true;
    const ctrl = new AbortController();

    const isTerminal = (j: JobInfo) =>
      j.status === 'done' || j.status === 'error' || j.status === 'cancelled';

    const poll = async () => {
      if (cancelled) return;
      const res = await listDesignerJobs(ctrl.signal);
      if (cancelled) return;
      setJobs(res.jobs);

      if (firstPoll) {
        // Seed the "already seen" set so existing terminal jobs don't toast.
        for (const j of res.jobs) {
          if (isTerminal(j)) knownTerminalRef.current.add(j.id);
        }
        firstPoll = false;
      } else {
        for (const j of res.jobs) {
          if (isTerminal(j) && !knownTerminalRef.current.has(j.id)) {
            knownTerminalRef.current.add(j.id);
            if (j.status === 'done') {
              toast(`Job ${j.kind} completed`, 'success');
            } else if (j.status === 'error') {
              toast(`Job ${j.kind} failed: ${j.error || ''}`, 'error');
            }
          }
        }
      }

      const hasActive = res.jobs.some(
        (j) => j.status === 'pending' || j.status === 'running',
      );
      timer = setTimeout(poll, hasActive ? 2000 : 15000);
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      ctrl.abort();
    };
  }, []);

  const activeCount = jobs.filter(
    (j) => j.status === 'pending' || j.status === 'running',
  ).length;

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={`px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg transition-colors ${
          activeCount > 0
            ? 'bg-amber-50 text-amber-700 border border-amber-200 animate-pulse'
            : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
        }`}
        aria-label={`Jobs panel (${activeCount} active)`}
        aria-expanded={open}
      >
        Jobs{activeCount > 0 ? ` (${activeCount})` : ''}
      </button>
      {open && (
        <div
          className="absolute right-0 top-full mt-1 w-[calc(100vw-2rem)] sm:w-80 max-w-sm bg-white border border-gray-200 rounded-lg shadow-lg z-20"
          role="region"
          aria-label="Background jobs"
        >
          <div className="px-3 py-2 border-b border-gray-100 flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-gray-600">
              Jobs ({jobs.length})
            </span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-xs text-gray-500 hover:text-gray-900"
              aria-label="Close jobs panel"
            >
              Close
            </button>
          </div>
          {jobs.length === 0 ? (
            <div className="text-xs text-gray-400 px-3 py-3 italic">
              No jobs yet.
            </div>
          ) : (
            <ul className="max-h-80 overflow-y-auto divide-y divide-gray-100">
              {jobs.map((j) => {
                const pct = Math.round(j.progress * 100);
                const barColor =
                  j.status === 'error'
                    ? 'bg-orange-500'
                    : j.status === 'done'
                    ? 'bg-blue-500'
                    : j.status === 'cancelled'
                    ? 'bg-gray-400'
                    : 'bg-amber-500';
                return (
                  <li key={j.id} className="px-3 py-2">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-semibold text-gray-900">
                        {j.kind}
                      </span>
                      <span
                        className={`text-[10px] font-mono uppercase px-1.5 py-0.5 rounded ${
                          j.status === 'done'
                            ? 'bg-blue-50 text-blue-700'
                            : j.status === 'error'
                            ? 'bg-orange-50 text-orange-700'
                            : j.status === 'cancelled'
                            ? 'bg-gray-100 text-gray-600'
                            : 'bg-amber-50 text-amber-700'
                        }`}
                      >
                        {j.status}
                      </span>
                    </div>
                    <div className="h-1.5 bg-gray-100 rounded overflow-hidden">
                      <div
                        className={`h-full ${barColor} transition-all`}
                        style={{ width: `${pct}%` }}
                        aria-label={`${pct}% complete`}
                      />
                    </div>
                    <div className="text-[10px] text-gray-500 mt-1 truncate">
                      {j.message || (j.error ? `Error: ${j.error}` : `${pct}%`)}
                    </div>
                    {(j.status === 'pending' || j.status === 'running') && (
                      <button
                        type="button"
                        onClick={() => void cancelDesignerJob(j.id)}
                        className="text-[10px] text-gray-500 hover:text-orange-600 mt-0.5"
                      >
                        Cancel
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
