export function ToolCallBlock({ block }: { block: { type: string; name: string; args?: string; status?: string; summary?: string; data?: unknown } }) {
  const isResult = block.type === 'tool_result';

  if (isResult) {
    return (
      <div className="flex items-start gap-2 py-0.5 pl-4 border-l border-gray-200">
        <svg className="w-3 h-3 mt-0.5 shrink-0 text-emerald-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
        </svg>
        <span className="text-xs text-gray-500">{block.summary}</span>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2 py-0.5">
      <div className="w-3 h-3 shrink-0 flex items-center justify-center">
        {block.status === 'running' ? (
          <div className="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
        ) : (
          <div className="w-2 h-2 rounded-full bg-gray-300" />
        )}
      </div>
      <span className="text-xs font-mono text-gray-400">
        {block.name}
        {block.args && <span className="text-gray-400 ml-1">{block.args}</span>}
      </span>
    </div>
  );
}
