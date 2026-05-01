import { useState, useEffect, useRef } from 'react';

interface Props {
  presets: string[];
  onPick: (value: string) => void;
  onClose: () => void;
  placeholder?: string;
  allowCustom?: boolean;
}

export function GoalChipPicker({
  presets,
  onPick,
  onClose,
  placeholder = 'Search or type custom...',
  allowCustom = true,
}: Props) {
  const [query, setQuery] = useState('');
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    setTimeout(() => {
      document.addEventListener('mousedown', handleClick);
      document.addEventListener('keydown', handleKey);
    }, 0);
    return () => {
      document.removeEventListener('mousedown', handleClick);
      document.removeEventListener('keydown', handleKey);
    };
  }, [onClose]);

  const filtered = presets.filter((p) =>
    !query || p.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div
      ref={ref}
      className="absolute z-50 mt-1 w-64 bg-white border border-gray-200 rounded-xl shadow-lg overflow-hidden"
    >
      <input
        type="text"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && query.trim()) {
            if (filtered[0]) onPick(filtered[0]);
            else if (allowCustom) onPick(query.trim());
          }
        }}
        placeholder={placeholder}
        autoFocus
        className="w-full px-3 py-2 text-xs border-b border-gray-100 focus:outline-none"
      />
      <div className="max-h-48 overflow-y-auto">
        {filtered.length === 0 && !query && (
          <p className="px-3 py-2 text-xs text-gray-400">Type to search…</p>
        )}
        {filtered.map((p) => (
          <button
            key={p}
            onClick={() => onPick(p)}
            className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 text-gray-700"
          >
            {p}
          </button>
        ))}
        {allowCustom && query && !filtered.includes(query) && (
          <button
            onClick={() => onPick(query.trim())}
            className="w-full text-left px-3 py-1.5 text-xs hover:bg-emerald-50 text-emerald-700 border-t border-gray-100"
          >
            + Add custom: <span className="font-medium">{query}</span>
          </button>
        )}
      </div>
    </div>
  );
}
