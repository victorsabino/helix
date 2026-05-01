import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { startPipeline } from '../api/client';
import { useRuns } from '../hooks/useRuns';

interface BatchResult {
  gene: string;
  variant: string;
  runId?: string;
  error?: string;
  status: 'pending' | 'running' | 'done' | 'error';
}

export function BatchInput() {
  const [text, setText] = useState('');
  const [results, setResults] = useState<BatchResult[]>([]);
  const [running, setRunning] = useState(false);
  const { addRun } = useRuns();
  const navigate = useNavigate();

  const lines = text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const parts = l.split(/[\s,]+/);
      return { gene: parts[0] ?? '', variant: parts.slice(1).join(' ') };
    })
    .filter((p) => p.gene && p.variant);

  const handleRun = async () => {
    if (lines.length === 0) return;
    setRunning(true);

    const initial: BatchResult[] = lines.map(({ gene, variant }) => ({
      gene,
      variant,
      status: 'pending',
    }));
    setResults(initial);

    for (let i = 0; i < lines.length; i++) {
      const { gene, variant } = lines[i];
      setResults((prev) =>
        prev.map((r, idx) => (idx === i ? { ...r, status: 'running' } : r))
      );
      try {
        const { job_id } = await startPipeline(gene, variant);
        const runId = addRun(job_id, gene, variant);
        setResults((prev) =>
          prev.map((r, idx) => (idx === i ? { ...r, status: 'done', runId } : r))
        );
      } catch (e: any) {
        setResults((prev) =>
          prev.map((r, idx) => (idx === i ? { ...r, status: 'error', error: e.message } : r))
        );
      }
    }
    setRunning(false);
  };

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold text-white mb-1">Batch Mode</h1>
        <p className="text-gray-400 text-sm">
          Paste multiple gene + variant pairs, one per line. Each will be submitted as a separate pipeline run.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-xs font-mono text-gray-400 uppercase tracking-widest">
          Gene Variant Pairs
        </label>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={8}
          disabled={running}
          placeholder={`COL5A1 p.Gly1065Ser\nBRCA1 p.Arg1699Gln\nTP53 p.Arg175His`}
          className="bg-gray-900 border border-gray-700 rounded-xl px-4 py-3 text-white font-mono text-sm placeholder-gray-600 focus:outline-none focus:border-blue-500 resize-none disabled:opacity-50"
        />
        <p className="text-xs text-gray-600 font-mono">
          {lines.length} pair{lines.length !== 1 ? 's' : ''} detected
        </p>
      </div>

      <button
        onClick={handleRun}
        disabled={running || lines.length === 0}
        className="self-start bg-blue-700 hover:bg-blue-600 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold px-6 py-2.5 rounded-lg transition text-sm"
      >
        {running ? 'Running…' : `Run ${lines.length} Analysis${lines.length !== 1 ? 'es' : ''}`}
      </button>

      {results.length > 0 && (
        <div className="flex flex-col gap-2">
          <h2 className="text-sm font-bold text-white">Batch Results</h2>
          {results.map((r, i) => (
            <div key={i} className="flex items-center gap-3 bg-gray-900 border border-gray-800 rounded-lg px-4 py-3">
              <div className="w-4 h-4 shrink-0">
                {r.status === 'pending' && <div className="w-4 h-4 rounded-full border-2 border-gray-700" />}
                {r.status === 'running' && <div className="w-4 h-4 rounded-full border-2 border-blue-400 border-t-transparent animate-spin" />}
                {r.status === 'done' && <div className="w-4 h-4 rounded-full bg-emerald-500 flex items-center justify-center">
                  <svg className="w-2.5 h-2.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                  </svg>
                </div>}
                {r.status === 'error' && <div className="w-4 h-4 rounded-full bg-red-500" />}
              </div>
              <div className="flex-1">
                <span className="text-sm text-white font-mono">{r.gene} {r.variant}</span>
                {r.error && <p className="text-xs text-red-400 font-mono mt-0.5">{r.error}</p>}
              </div>
              {r.runId && (
                <button
                  onClick={() => navigate(`/pipeline/${r.runId}`)}
                  className="text-xs text-blue-400 hover:text-blue-300 font-mono transition"
                >
                  View →
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
