export function SourcesBlock({ block }: { block: { items: Array<{ title: string; url: string }> } }) {
  if (!block.items?.length) return null;
  return (
    <div className="mt-2 flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-wider text-gray-400 font-medium">Sources</span>
      {block.items.map((s, i) => (
        <a
          key={i}
          href={s.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-gray-500 hover:text-gray-700 truncate transition-colors flex items-center gap-1.5"
        >
          <svg className="w-3 h-3 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 6H5.25A2.25 2.25 0 003 8.25v10.5A2.25 2.25 0 005.25 21h10.5A2.25 2.25 0 0018 18.75V10.5m-10.5 6L21 3m0 0h-5.25M21 3v5.25" />
          </svg>
          {s.title}
        </a>
      ))}
    </div>
  );
}
