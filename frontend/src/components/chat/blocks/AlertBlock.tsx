interface AlertBlockData {
  type: 'alert';
  severity: 'critical' | 'high' | 'medium' | 'low';
  gene?: string;
  drug?: string;
  message: string;
  recommendation?: string;
  citation?: { source?: string; title?: string; url?: string };
}

function severityStyles(severity: string) {
  switch (severity) {
    case 'critical': return { bg: 'bg-red-50 border-red-200', icon: 'text-red-600', badge: 'bg-red-100 text-red-700 border-red-200' };
    case 'high': return { bg: 'bg-amber-50 border-amber-200', icon: 'text-amber-600', badge: 'bg-amber-100 text-amber-700 border-amber-200' };
    case 'medium': return { bg: 'bg-yellow-50 border-yellow-200', icon: 'text-yellow-600', badge: 'bg-yellow-100 text-yellow-700 border-yellow-200' };
    default: return { bg: 'bg-blue-50 border-blue-200', icon: 'text-blue-600', badge: 'bg-blue-100 text-blue-700 border-blue-200' };
  }
}

export function AlertBlock({ block }: { block: AlertBlockData }) {
  const s = severityStyles(block.severity);
  return (
    <div className={`rounded-xl border p-4 flex gap-3 ${s.bg}`}>
      <span className={`mt-0.5 shrink-0 ${s.icon}`}>
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
        </svg>
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap mb-1">
          {block.gene && (
            <span className="text-sm font-semibold text-gray-900 font-mono">{block.gene}</span>
          )}
          {block.drug && (
            <>
              <span className="text-gray-400 text-xs">×</span>
              <span className="text-sm font-semibold text-gray-900 font-mono">{block.drug}</span>
            </>
          )}
          <span className={`text-xs px-2 py-0.5 rounded-full border font-medium ${s.badge}`}>
            {block.severity.toUpperCase()}
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full border bg-emerald-50 text-emerald-700 border-emerald-200 font-medium">
            CPIC
          </span>
        </div>
        <p className="text-sm text-gray-700">{block.message}</p>
        {block.recommendation && (
          <p className="text-xs text-gray-500 mt-1.5 leading-relaxed">{block.recommendation}</p>
        )}
        {block.citation?.url && (
          <a
            href={block.citation.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-block mt-2 text-xs text-emerald-600 hover:text-emerald-700 underline underline-offset-2"
          >
            {block.citation.source ?? 'Source'}: {block.citation.title}
          </a>
        )}
      </div>
    </div>
  );
}
