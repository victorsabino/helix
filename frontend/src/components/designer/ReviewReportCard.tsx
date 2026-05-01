import { useState } from 'react';
import type { ReviewReport } from '../../api/designer';

interface Props {
  reports: ReviewReport[];
}

const REVIEWER_LABELS: Record<ReviewReport['reviewer'], string> = {
  pharma: 'Pharma',
  safety: 'Safety',
  synthesis: 'Synthesis',
  novelty: 'Novelty',
};

function scoreColor(score: number): { bg: string; text: string; ring: string } {
  if (score >= 80) return { bg: 'bg-blue-50', text: 'text-blue-700', ring: 'ring-blue-300' };
  if (score >= 55) return { bg: 'bg-amber-50', text: 'text-amber-700', ring: 'ring-amber-300' };
  return { bg: 'bg-orange-50', text: 'text-orange-700', ring: 'ring-orange-300' };
}

function severityColor(sev: 'high' | 'medium' | 'low'): string {
  if (sev === 'high') return 'text-orange-700';
  if (sev === 'medium') return 'text-amber-700';
  return 'text-gray-600';
}

// Collapsible card rendering the four reviewer subagent reports in a grid.
// Each card shows the score, recommendation, and expandable findings list.
export function ReviewReportCard({ reports }: Props) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (!reports.length) return null;

  return (
    <div
      className="border border-gray-200 rounded-lg bg-white my-2"
      role="region"
      aria-label="Reviewer subagent reports"
    >
      <div className="border-b border-gray-200 px-3 py-2 text-xs font-semibold text-gray-600 uppercase tracking-wider">
        Review reports ({reports.length})
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 p-2">
        {reports.map((r) => {
          const c = scoreColor(r.score);
          const isOpen = expanded[r.reviewer] ?? false;
          return (
            <div
              key={r.reviewer}
              className="border border-gray-200 rounded-md overflow-hidden"
            >
              <button
                type="button"
                onClick={() =>
                  setExpanded((prev) => ({ ...prev, [r.reviewer]: !isOpen }))
                }
                className={`w-full text-left px-2.5 py-2 ${c.bg} hover:brightness-95 transition`}
                aria-expanded={isOpen}
              >
                <div className="flex items-center justify-between">
                  <span className={`text-xs font-semibold ${c.text}`}>
                    {REVIEWER_LABELS[r.reviewer] || r.reviewer}
                  </span>
                  <span
                    className={`text-lg font-bold ${c.text} ring-2 ${c.ring} rounded-full w-9 h-9 flex items-center justify-center`}
                    aria-label={`Score ${r.score} out of 100`}
                  >
                    {r.score}
                  </span>
                </div>
                <div className="text-[11px] text-gray-700 mt-1 line-clamp-2">
                  {r.recommendation}
                </div>
              </button>
              {isOpen && (
                <div className="px-2.5 py-2 text-xs space-y-1 border-t border-gray-100">
                  {r.findings.map((f, i) => (
                    <div key={i} className="flex items-start gap-1.5">
                      <span
                        className={`font-mono text-[9px] uppercase ${severityColor(
                          f.severity,
                        )} shrink-0 mt-0.5`}
                      >
                        [{f.severity}]
                      </span>
                      <span className="text-gray-700">{f.text}</span>
                    </div>
                  ))}
                  {r.nearest && r.nearest.length > 0 && (
                    <div className="text-[10px] text-gray-500 mt-1.5 pt-1.5 border-t border-gray-100">
                      Nearest:{' '}
                      {r.nearest
                        .slice(0, 3)
                        .map((n) => `${n.name} (${n.similarity.toFixed(2)})`)
                        .join(', ')}
                    </div>
                  )}
                  {r.sa_score != null && (
                    <div className="text-[10px] text-gray-500 mt-1">
                      SA score: {r.sa_score.toFixed(2)}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
