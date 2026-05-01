export function CompactCard({ block }: { block: { gene: string; drug: string; level: string; recommendation: string; url?: string } }) {
  return (
    <div className="my-2 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2.5 max-w-md">
      <div className="flex items-center gap-2 mb-1.5">
        <span className="text-xs font-mono text-gray-500">{block.gene}</span>
        <span className="text-[10px] text-gray-400">×</span>
        <span className="text-xs font-mono font-medium text-gray-900">{block.drug}</span>
        {block.level && (
          <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 font-mono">
            {block.level}
          </span>
        )}
      </div>
      <p className="text-xs text-gray-600 leading-relaxed line-clamp-2">
        {block.recommendation}
      </p>
      {block.url && (
        <a href={block.url} target="_blank" rel="noopener noreferrer"
           className="text-[10px] text-emerald-600 hover:text-emerald-400 mt-1 inline-block">
          View guideline →
        </a>
      )}
    </div>
  );
}
