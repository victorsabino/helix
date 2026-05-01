import { VariantInput } from '../components/VariantInput';

interface Props {
  onSubmit: (gene: string, variant: string) => void;
  loading: boolean;
}

export function Home({ onSubmit, loading }: Props) {
  return (
    <div className="min-h-screen bg-gray-950 flex flex-col items-center justify-center px-4">
      <div className="mb-12 text-center">
        <div className="inline-flex items-center gap-2 mb-4">
          <div className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-xs font-mono text-emerald-500 uppercase tracking-widest">AI Drug Discovery</span>
        </div>
        <h1 className="text-5xl font-bold text-white tracking-tight mb-3">
          Helix
        </h1>
        <p className="text-gray-400 text-lg max-w-md">
          Enter a gene and variant to launch the multi-layer drug discovery pipeline.
          AI-driven analysis from variant to candidate molecule.
        </p>
      </div>

      <VariantInput onSubmit={onSubmit} loading={loading} />

      <div className="mt-16 grid grid-cols-2 sm:grid-cols-4 gap-6 max-w-2xl w-full text-center">
        {[
          { icon: '🔬', label: 'Variant Analysis' },
          { icon: '🧬', label: 'Protein Structure' },
          { icon: '⚗️', label: 'Molecule Generation' },
          { icon: '📊', label: 'Scoring & Ranking' },
        ].map(({ icon, label }) => (
          <div key={label} className="flex flex-col items-center gap-2">
            <div className="text-2xl">{icon}</div>
            <p className="text-xs font-mono text-gray-600 uppercase tracking-wider">{label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
