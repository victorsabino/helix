import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { startPipeline } from '../api/client';
import { useRuns } from '../hooks/useRuns';

function formatRelative(iso: string) {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hr ago`;
  return `${Math.floor(hrs / 24)} days ago`;
}

export function NewAnalysis() {
  const [gene, setGene] = useState('');
  const [variant, setVariant] = useState('');
  const [advanced, setAdvanced] = useState(false);
  const [mode, setMode] = useState<'fast' | 'deep'>('fast');
  const [count, setCount] = useState(50);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const { addRun, runs } = useRuns();

  const recentRuns = runs.slice(0, 3);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gene.trim() || !variant.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const { job_id } = await startPipeline(gene.trim(), variant.trim());
      const runId = addRun(job_id, gene.trim(), variant.trim());
      navigate(`/analysis/${runId}`);
    } catch (err: any) {
      setError(err.message);
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-[70vh] px-4">
      <div className="w-full max-w-lg">
        <div className="mb-8">
          <h1 className="text-2xl font-semibold tracking-tight text-gray-900">New Analysis</h1>
          <p className="text-sm text-gray-500 mt-1">Find therapeutic candidates for a genetic variant.</p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-mono text-gray-500 uppercase tracking-widest">Gene symbol</label>
            <input
              type="text"
              value={gene}
              onChange={(e) => setGene(e.target.value)}
              placeholder="COL5A1"
              disabled={loading}
              className="bg-white border border-gray-300 rounded-lg px-4 py-3 text-gray-900 font-mono placeholder-gray-400 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500/50 transition disabled:opacity-50"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-mono text-gray-500 uppercase tracking-widest">Variant (HGVS)</label>
            <input
              type="text"
              value={variant}
              onChange={(e) => setVariant(e.target.value)}
              placeholder="p.Gly874Glu"
              disabled={loading}
              className="bg-white border border-gray-300 rounded-lg px-4 py-3 text-gray-900 font-mono placeholder-gray-400 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500/50 transition disabled:opacity-50"
            />
          </div>

          {/* Advanced */}
          <div className="border border-gray-200 rounded-lg overflow-hidden">
            <button
              type="button"
              onClick={() => setAdvanced((v) => !v)}
              className="w-full flex items-center justify-between px-4 py-3 text-sm text-gray-500 hover:text-gray-700 transition-colors"
            >
              <span>Advanced options</span>
              <svg
                className={`w-4 h-4 transition-transform ${advanced ? 'rotate-180' : ''}`}
                fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 8.25l-7.5 7.5-7.5-7.5" />
              </svg>
            </button>

            {advanced && (
              <div className="border-t border-gray-200 px-4 py-4 flex flex-col gap-4">
                <div className="flex flex-col gap-2">
                  <label className="text-xs font-mono text-gray-500 uppercase tracking-widest">Generation mode</label>
                  <div className="flex gap-4">
                    {(['fast', 'deep'] as const).map((m) => (
                      <label key={m} className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="radio"
                          name="mode"
                          value={m}
                          checked={mode === m}
                          onChange={() => setMode(m)}
                          className="accent-emerald-500"
                        />
                        <span className="text-sm text-gray-700 capitalize">{m}</span>
                      </label>
                    ))}
                  </div>
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-mono text-gray-500 uppercase tracking-widest">Molecules to generate</label>
                  <input
                    type="number"
                    value={count}
                    onChange={(e) => setCount(Number(e.target.value))}
                    min={10}
                    max={200}
                    className="bg-white border border-gray-300 rounded-lg px-4 py-2.5 text-gray-900 font-mono w-32 focus:outline-none focus:border-emerald-500 transition"
                  />
                </div>
              </div>
            )}
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-red-600 font-mono text-sm">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !gene.trim() || !variant.trim()}
            className="mt-2 bg-emerald-600 hover:bg-emerald-700 disabled:bg-gray-100 disabled:text-gray-400 text-white font-semibold py-3 px-6 rounded-lg transition flex items-center justify-center gap-2 text-sm"
          >
            {loading ? (
              <>
                <span className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                Starting...
              </>
            ) : (
              <>Start Analysis <span className="text-emerald-400">→</span></>
            )}
          </button>
        </form>

        {recentRuns.length > 0 && (
          <div className="mt-8 flex flex-col gap-2">
            <p className="text-xs font-mono text-gray-400 uppercase tracking-widest">Recent</p>
            {recentRuns.map((run) => (
              <button
                key={run.id}
                onClick={() => navigate(`/analysis/${run.id}`)}
                className="flex items-center justify-between text-left px-4 py-2.5 rounded-lg bg-white border border-gray-200 hover:border-gray-300 transition-colors group shadow-sm"
              >
                <span className="text-sm text-gray-700 group-hover:text-gray-900 font-mono">
                  {run.gene} <span className="text-gray-400">{run.variant}</span>
                </span>
                <span className="text-xs text-gray-400 font-mono">{formatRelative(run.createdAt)}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
