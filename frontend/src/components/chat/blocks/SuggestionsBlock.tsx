export function SuggestionsBlock({ block, onSend }: { block: { items: string[] }; onSend: (text: string) => void }) {
  if (!block.items?.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5 mt-2">
      {block.items.map((item, i) => (
        <button
          key={i}
          onClick={() => onSend(item)}
          className="text-xs px-2.5 py-1 rounded-full bg-gray-100 hover:bg-gray-200 border border-gray-200 text-gray-600 hover:text-gray-900 transition-colors"
        >
          {item}
        </button>
      ))}
    </div>
  );
}
