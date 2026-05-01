const QUICK_QUERIES = [
  { label: 'CYP2D6 + codeine', query: 'CYP2D6 *4/*4 on codeine — is it safe?' },
  { label: 'Check interactions', query: 'Check interactions between clopidogrel and omeprazole' },
  { label: 'Upload genetic test', query: '/check ' },
  { label: '/explain CYP2C19', query: '/explain CYP2C19' },
];

export function QuickActions({ onSelect }: { onSelect: (query: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center h-full min-h-[60vh] gap-10 select-none">
      {/* Icon + headline */}
      <div className="text-center">
        <div className="text-4xl mb-5">🧬</div>
        <h2 className="text-xl font-semibold text-gray-900 mb-2 tracking-tight">Welcome to Helix</h2>
        <p className="text-gray-500 text-sm max-w-xs leading-relaxed">
          Ask about drug interactions,{' '}
          pharmacogenomics, or patient care.
        </p>
      </div>

      {/* Quick action pills */}
      <div className="flex flex-wrap gap-2 justify-center max-w-md">
        {QUICK_QUERIES.map((q) => (
          <button
            key={q.label}
            onClick={() => onSelect(q.query)}
            className="px-4 py-2 rounded-full bg-gray-100 border border-gray-200 text-gray-600 text-sm hover:bg-gray-200 hover:border-emerald-300 hover:text-gray-900 transition-all duration-150 font-mono text-xs"
          >
            {q.label}
          </button>
        ))}
      </div>
    </div>
  );
}
