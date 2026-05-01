import { useState, type FormEvent } from 'react';

interface Props {
  onSubmit: (gene: string, variant: string) => void;
  loading: boolean;
}

export function VariantInput({ onSubmit, loading }: Props) {
  const [gene, setGene] = useState('');
  const [variant, setVariant] = useState('');

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (gene.trim() && variant.trim()) {
      onSubmit(gene.trim(), variant.trim());
    }
  };

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4 w-full max-w-md">
      <div className="flex flex-col gap-1">
        <label className="text-xs font-mono text-gray-400 uppercase tracking-widest">Gene</label>
        <input
          type="text"
          value={gene}
          onChange={(e) => setGene(e.target.value)}
          placeholder="COL5A1"
          disabled={loading}
          className="bg-gray-900 border border-gray-700 rounded-lg px-4 py-3 text-white font-mono placeholder-gray-600 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition disabled:opacity-50"
        />
      </div>
      <div className="flex flex-col gap-1">
        <label className="text-xs font-mono text-gray-400 uppercase tracking-widest">Variant</label>
        <input
          type="text"
          value={variant}
          onChange={(e) => setVariant(e.target.value)}
          placeholder="p.Gly1065Ser"
          disabled={loading}
          className="bg-gray-900 border border-gray-700 rounded-lg px-4 py-3 text-white font-mono placeholder-gray-600 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 transition disabled:opacity-50"
        />
      </div>
      <button
        type="submit"
        disabled={loading || !gene.trim() || !variant.trim()}
        className="mt-2 bg-emerald-600 hover:bg-emerald-500 disabled:bg-gray-700 disabled:text-gray-500 text-white font-semibold py-3 px-6 rounded-lg transition flex items-center justify-center gap-2"
      >
        {loading ? (
          <>
            <span className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            Starting...
          </>
        ) : (
          'Analyze'
        )}
      </button>
    </form>
  );
}
