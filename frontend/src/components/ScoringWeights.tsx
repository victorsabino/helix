interface Weights {
  binding: number;
  safety: number;
  druglikeness: number;
}

interface Props {
  weights: Weights;
  onChange: (w: Weights) => void;
}

export function ScoringWeights({ weights, onChange }: Props) {
  const total = weights.binding + weights.safety + weights.druglikeness;

  const handle = (key: keyof Weights, value: number) => {
    onChange({ ...weights, [key]: value });
  };

  return (
    <div className="bg-gray-900 border border-purple-900/50 rounded-xl p-5">
      <h3 className="text-sm font-bold text-purple-300 mb-4">Custom Scoring Weights</h3>
      <p className="text-xs text-gray-500 mb-4">
        Adjust the importance of each factor. Molecules will be re-ranked accordingly.
        Total weight: {total}
      </p>
      <div className="flex flex-col gap-4">
        {(
          [
            { key: 'binding' as const, label: 'Binding Affinity', color: 'accent-blue-500' },
            { key: 'safety' as const, label: 'Safety Profile', color: 'accent-emerald-500' },
            { key: 'druglikeness' as const, label: 'Druglikeness (QED)', color: 'accent-purple-500' },
          ] as const
        ).map(({ key, label, color }) => (
          <div key={key} className="flex items-center gap-4">
            <label className="text-sm text-gray-300 w-40 shrink-0">{label}</label>
            <input
              type="range"
              min={0}
              max={100}
              value={weights[key]}
              onChange={(e) => handle(key, Number(e.target.value))}
              className={`flex-1 h-2 rounded-full ${color} cursor-pointer`}
            />
            <span className="text-sm font-mono text-gray-400 w-8 text-right">{weights[key]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
