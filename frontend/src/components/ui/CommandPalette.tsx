import { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';

interface SearchResult {
  patients: Array<{ id: number; name: string; mrn?: string }>;
  genes: string[];
  drugs: string[];
}

interface CommandItem {
  id: string;
  type: 'patient' | 'gene' | 'drug' | 'action';
  label: string;
  sublabel?: string;
  onSelect: () => void;
}

const ACTIONS = [
  { id: 'new-patient', label: 'New Patient', path: '/patients' },
  { id: 'new-analysis', label: 'New Analysis', path: '/new' },
  { id: 'check-interactions', label: 'Check Interactions', path: '/chat' },
];

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult>({ patients: [], genes: [], drugs: [] });
  const [loading, setLoading] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!query.trim()) {
      setResults({ patients: [], genes: [], drugs: [] });
      return;
    }

    const controller = new AbortController();
    setLoading(true);

    fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal })
      .then((r) => r.json())
      .then((data: SearchResult) => {
        setResults(data);
        setActiveIndex(0);
        setLoading(false);
      })
      .catch(() => setLoading(false));

    return () => controller.abort();
  }, [query]);

  const buildItems = useCallback((): CommandItem[] => {
    const items: CommandItem[] = [];

    for (const p of results.patients) {
      items.push({
        id: `patient-${p.id}`,
        type: 'patient',
        label: p.name,
        sublabel: p.mrn ? `MRN: ${p.mrn}` : undefined,
        onSelect: () => { navigate(`/patients/${p.id}`); onClose(); },
      });
    }

    for (const g of results.genes) {
      items.push({
        id: `gene-${g}`,
        type: 'gene',
        label: g,
        sublabel: 'Gene — open in chat',
        onSelect: () => { navigate(`/chat?q=${encodeURIComponent(g)}`); onClose(); },
      });
    }

    for (const d of results.drugs) {
      items.push({
        id: `drug-${d}`,
        type: 'drug',
        label: d,
        sublabel: 'Drug — open in chat',
        onSelect: () => { navigate(`/chat?q=${encodeURIComponent(d)}`); onClose(); },
      });
    }

    const filteredActions = query
      ? ACTIONS.filter((a) => a.label.toLowerCase().includes(query.toLowerCase()))
      : ACTIONS;

    for (const a of filteredActions) {
      items.push({
        id: a.id,
        type: 'action',
        label: a.label,
        onSelect: () => { navigate(a.path); onClose(); },
      });
    }

    return items;
  }, [results, query, navigate, onClose]);

  const items = buildItems();

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, items.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (items[activeIndex]) items[activeIndex].onSelect();
    }
  };

  const typeIcon: Record<CommandItem['type'], string> = {
    patient: '👤',
    gene: '🧬',
    drug: '💊',
    action: '⚡',
  };

  const typeLabel: Record<CommandItem['type'], string> = {
    patient: 'Patients',
    gene: 'Genes',
    drug: 'Drugs',
    action: 'Actions',
  };

  // Group items by type for section headers
  const sections: Array<{ type: CommandItem['type']; items: CommandItem[] }> = [];
  const typeOrder: CommandItem['type'][] = ['patient', 'gene', 'drug', 'action'];
  for (const type of typeOrder) {
    const group = items.filter((i) => i.type === type);
    if (group.length > 0) sections.push({ type, items: group });
  }

  let globalIndex = 0;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[15vh]"
      onClick={onClose}
    >
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

      {/* Panel */}
      <div
        className="relative w-full max-w-xl mx-4 bg-white border border-gray-200 rounded-xl shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Input */}
        <div className="flex items-center gap-3 px-4 py-3 border-b border-gray-200">
          <svg className="w-4 h-4 text-gray-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search patients, genes, drugs..."
            className="flex-1 bg-transparent text-gray-900 placeholder-gray-400 text-sm outline-none"
          />
          {loading && (
            <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin shrink-0" />
          )}
          <kbd className="shrink-0 text-xs text-gray-400 border border-gray-200 rounded px-1.5 py-0.5">Esc</kbd>
        </div>

        {/* Results */}
        <div className="max-h-[400px] overflow-y-auto py-2">
          {sections.length === 0 && !loading && (
            <div className="px-4 py-8 text-center text-sm text-gray-400">
              {query ? 'No results found' : 'Type to search patients, genes, or drugs'}
            </div>
          )}

          {sections.map(({ type, items: sectionItems }) => (
            <div key={type}>
              <div className="px-4 py-1.5 text-xs font-medium text-gray-400 uppercase tracking-wider">
                {typeLabel[type]}
              </div>
              {sectionItems.map((item) => {
                const idx = globalIndex++;
                const isActive = idx === activeIndex;
                return (
                  <button
                    key={item.id}
                    onClick={item.onSelect}
                    onMouseEnter={() => setActiveIndex(idx)}
                    className={`w-full flex items-center gap-3 px-4 py-2.5 text-sm transition-colors text-left ${
                      isActive ? 'bg-gray-100 text-gray-900' : 'text-gray-700 hover:bg-gray-50'
                    }`}
                  >
                    <span className="text-base shrink-0">{typeIcon[item.type]}</span>
                    <div className="flex-1 min-w-0">
                      <div className="truncate font-medium">{item.label}</div>
                      {item.sublabel && (
                        <div className="text-xs text-gray-500 truncate">{item.sublabel}</div>
                      )}
                    </div>
                    {isActive && (
                      <kbd className="text-xs text-gray-400 border border-gray-200 rounded px-1.5 py-0.5 shrink-0">↵</kbd>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
