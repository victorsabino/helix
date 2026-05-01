import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useRuns } from '../hooks/useRuns';
import { Dot } from '../components/ui/Dot';
import type { StoredRun } from '../types';

function formatRelative(iso: string) {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hr ago`;
  return `${Math.floor(hrs / 24)} days ago`;
}

function getBestAffinity(run: StoredRun) {
  if (!run.molecules?.length) return null;
  return Math.min(...run.molecules.map((m) => m.binding_affinity));
}

function getSafetyLabel(run: StoredRun): { text: string; color: 'green' | 'amber' | 'red' | 'gray' } {
  if (!run.molecules?.length) return { text: 'Pending', color: 'gray' };
  const hasConcern = run.molecules.some(
    (m) => m.admet_profile && (m.admet_profile.herg_inhibitor > 0.5 || m.admet_profile.ames_mutagenicity > 0.5)
  );
  if (hasConcern) return { text: 'Review', color: 'amber' };
  return { text: 'Safe', color: 'green' };
}

function statusDotColor(status: StoredRun['status']): 'green' | 'amber' | 'red' | 'gray' | 'blue' {
  if (status === 'completed') return 'green';
  if (status === 'running') return 'blue';
  if (status === 'failed') return 'red';
  return 'gray';
}

export function AnalysesList() {
  const { runs } = useRuns();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');

  const filtered = runs.filter((r) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      r.gene.toLowerCase().includes(q) ||
      r.variant.toLowerCase().includes(q) ||
      r.id.includes(q)
    );
  });

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-gray-900">Analyses</h1>
          <p className="text-sm text-gray-500 mt-0.5">{runs.length} total runs</p>
        </div>
        <button
          onClick={() => navigate('/new')}
          className="flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-600 text-white rounded-lg text-sm font-medium transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          New Analysis
        </button>
      </div>

      {/* Search */}
      <div className="relative">
        <svg className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
        </svg>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by gene, variant, or ID…"
          className="w-full bg-white border border-gray-300 rounded-lg pl-10 pr-4 py-2.5 text-sm text-gray-900 placeholder-gray-400 font-mono focus:outline-none focus:border-gray-400 transition"
        />
      </div>

      {/* List */}
      {filtered.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-gray-400">
          {runs.length === 0 ? (
            <>
              <p className="text-sm mb-3">No analyses yet.</p>
              <button onClick={() => navigate('/new')} className="text-sm text-emerald-500 hover:underline">
                Start your first analysis →
              </button>
            </>
          ) : (
            <p className="text-sm">No results for "{search}"</p>
          )}
        </div>
      ) : (
        <div className="border border-gray-200 rounded-xl overflow-hidden bg-white shadow-sm">
          {filtered.map((run, i) => {
            const best = getBestAffinity(run);
            const safety = getSafetyLabel(run);
            return (
              <button
                key={run.id}
                onClick={() => navigate(`/analysis/${run.id}`)}
                className={`w-full text-left px-5 py-4 flex items-center gap-4 hover:bg-gray-50 transition-colors ${
                  i < filtered.length - 1 ? 'border-b border-gray-200' : ''
                }`}
              >
                <Dot
                  color={statusDotColor(run.status)}
                  pulse={run.status === 'running'}
                  size="md"
                />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-medium text-gray-900 text-sm">{run.gene}</span>
                    <span className="text-gray-500 font-mono text-sm">{run.variant}</span>
                  </div>
                  <div className="flex items-center gap-3 mt-0.5 text-xs text-gray-400 font-mono">
                    {run.molecules?.length ? (
                      <>
                        <span>{run.molecules.length} candidates</span>
                        {best != null && <span>Best: {best.toFixed(2)} kcal/mol</span>}
                        <span className={safety.color === 'green' ? 'text-emerald-500' : safety.color === 'amber' ? 'text-amber-500' : 'text-gray-500'}>
                          {safety.color === 'green' ? '✓' : '⚠'} {safety.text}
                        </span>
                      </>
                    ) : (
                      <span className="text-gray-400">
                        {run.status === 'running' ? 'Running…' : run.status === 'failed' ? 'Failed' : 'Pending'}
                      </span>
                    )}
                  </div>
                </div>
                <span className="text-xs text-gray-400 font-mono shrink-0">{formatRelative(run.createdAt)}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
