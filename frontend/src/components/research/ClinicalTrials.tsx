import { useEffect, useState } from 'react';
import { searchTrials } from '../../api/client';
import type { Trial } from '../../api/client';

interface ClinicalTrialsProps {
  query: string;
}

function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  if (s.includes('recruit')) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
        {status}
      </span>
    );
  }
  if (s.includes('active') || s.includes('enrolling')) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200">
        {status}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200">
      {status}
    </span>
  );
}

export function ClinicalTrials({ query }: ClinicalTrialsProps) {
  const [trials, setTrials] = useState<Trial[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!query) return;
    setLoading(true);
    setError(null);
    searchTrials(query)
      .then((data) => setTrials(data.studies))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load trials'))
      .finally(() => setLoading(false));
  }, [query]);

  if (loading) {
    return (
      <div className="flex items-center gap-3 py-8 text-gray-400">
        <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        <span className="text-sm">Searching ClinicalTrials.gov…</span>
      </div>
    );
  }

  if (error) {
    return <div className="text-sm text-red-500 py-4">{error}</div>;
  }

  if (trials.length === 0) {
    return <div className="text-sm text-gray-400 py-4">No trials found for "{query}"</div>;
  }

  return (
    <div className="flex flex-col gap-1">
      <p className="text-xs text-gray-400 font-mono mb-3">{trials.length} trials found</p>
      <div className="flex flex-col gap-4">
        {trials.map((trial) => (
          <div key={trial.nct_id} className="border-b border-gray-100 pb-4 last:border-b-0 last:pb-0">
            <div className="flex items-start gap-2 flex-wrap mb-1.5">
              <StatusBadge status={trial.status} />
              {trial.phase && (
                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-purple-50 text-purple-700 border border-purple-200">
                  {trial.phase}
                </span>
              )}
              <span className="text-xs text-gray-400 font-mono">{trial.nct_id}</span>
            </div>
            <a
              href={trial.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm font-medium text-gray-800 hover:text-emerald-700 transition leading-snug block"
            >
              {trial.title}
            </a>
            {trial.summary && (
              <p className="text-xs text-gray-500 mt-1 line-clamp-2">{trial.summary}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
