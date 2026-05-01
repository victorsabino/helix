import { useEffect, useState } from 'react';
import { searchLiterature } from '../../api/client';
import type { Paper } from '../../api/client';

interface LiteraturePanelProps {
  query: string;
}

export function LiteraturePanel({ query }: LiteraturePanelProps) {
  const [papers, setPapers] = useState<Paper[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!query) return;
    setLoading(true);
    setError(null);
    searchLiterature(query)
      .then((data) => setPapers(data.papers))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load papers'))
      .finally(() => setLoading(false));
  }, [query]);

  if (loading) {
    return (
      <div className="flex items-center gap-3 py-8 text-gray-400">
        <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
        <span className="text-sm">Searching PubMed…</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-sm text-red-500 py-4">{error}</div>
    );
  }

  if (papers.length === 0) {
    return (
      <div className="text-sm text-gray-400 py-4">No papers found for "{query}"</div>
    );
  }

  return (
    <div className="flex flex-col gap-1">
      <p className="text-xs text-gray-400 font-mono mb-3">{papers.length} papers found</p>
      <div className="flex flex-col gap-3">
        {papers.map((paper) => (
          <div key={paper.pmid} className="border-b border-gray-100 pb-3 last:border-b-0 last:pb-0">
            <a
              href={paper.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm font-medium text-emerald-600 hover:text-emerald-700 transition leading-snug block"
            >
              {paper.title}
            </a>
            <p className="text-xs text-gray-500 mt-1 font-mono">
              {paper.authors.slice(0, 3).join(', ')}{paper.authors.length > 3 ? ' et al.' : ''}
            </p>
            <p className="text-xs text-gray-400 font-mono">
              {paper.journal} · {paper.date}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
