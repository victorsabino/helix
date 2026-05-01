interface Props {
  value: string | number;
  label: string;
  sub?: string;
  accent?: boolean;
  indicator?: 'good' | 'moderate' | 'none';
}

const INDICATOR = {
  good: { icon: '\u2191', color: 'text-blue-600', bg: 'bg-blue-50' },
  moderate: { icon: '\u2192', color: 'text-amber-600', bg: 'bg-amber-50' },
  none: null,
};

export function MetricCard({ value, label, sub, accent = false, indicator = 'none' }: Props) {
  const ind = INDICATOR[indicator];
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-5 flex flex-col gap-1 shadow-sm">
      <div className="flex items-center gap-2">
        <span className={`text-3xl font-mono font-semibold tracking-tight ${accent ? 'text-blue-600' : 'text-gray-900'}`}>
          {value}
        </span>
        {ind && (
          <span className={`text-xs font-mono font-medium px-1.5 py-0.5 rounded ${ind.color} ${ind.bg}`}>
            {ind.icon}
          </span>
        )}
      </div>
      <span className="text-xs text-gray-500 font-mono uppercase tracking-wider">{label}</span>
      {sub && <span className="text-xs text-gray-400 font-mono mt-0.5">{sub}</span>}
    </div>
  );
}
