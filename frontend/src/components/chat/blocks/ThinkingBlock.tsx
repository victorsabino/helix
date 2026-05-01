export function ThinkingBlock({ block }: { block: { content: string } }) {
  return (
    <div className="flex items-center gap-2 py-1">
      <div className="w-1.5 h-1.5 rounded-full bg-gray-500 animate-pulse" />
      <span className="text-xs text-gray-500 font-mono">{block.content}</span>
    </div>
  );
}
