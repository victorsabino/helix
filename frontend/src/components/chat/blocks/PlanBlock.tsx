interface PlanStep {
  id: string;
  label: string;
  status: 'pending' | 'running' | 'completed' | 'error' | 'skipped' | 'cancelled';
  result_summary?: string;
}

interface PlanBlockData {
  type: 'plan';
  plan_id: string;
  title: string;
  steps: PlanStep[];
  current_step: number;
}

const STATUS_ICONS: Record<string, string> = {
  pending: '○',
  running: '●',
  completed: '✓',
  error: '✗',
  skipped: '–',
  cancelled: '·',
};

const STATUS_COLORS: Record<string, string> = {
  pending: 'text-gray-400',
  running: 'text-blue-600',
  completed: 'text-emerald-600',
  error: 'text-red-600',
  skipped: 'text-gray-400',
  cancelled: 'text-gray-300',
};

export function PlanBlock({ block }: { block: PlanBlockData }) {
  const completed = block.steps.filter((s) => s.status === 'completed').length;
  const total = block.steps.length;
  const pct = total > 0 ? Math.round((completed / total) * 100) : 0;

  return (
    <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
        <div>
          <h4 className="text-sm font-medium text-gray-900">{block.title}</h4>
          <p className="text-xs text-gray-500 mt-0.5">
            {completed}/{total} steps · {pct}% complete
          </p>
        </div>
        <div className="w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-emerald-500 rounded-full transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>
      <div className="px-4 py-3 space-y-1.5">
        {block.steps.map((step) => (
          <div key={step.id} className="flex items-start gap-2.5">
            <span className={`text-sm font-mono mt-0.5 ${STATUS_COLORS[step.status] || 'text-gray-600'} ${step.status === 'running' ? 'animate-pulse' : ''}`}>
              {STATUS_ICONS[step.status] || '○'}
            </span>
            <div className="flex-1 min-w-0">
              <p className={`text-sm ${step.status === 'completed' ? 'text-gray-600' : step.status === 'running' ? 'text-gray-900 font-medium' : step.status === 'cancelled' || step.status === 'skipped' ? 'text-gray-300 line-through' : 'text-gray-400'}`}>
                {step.label}
              </p>
              {step.result_summary && (
                <p className="text-xs text-gray-500 mt-0.5">{step.result_summary}</p>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
