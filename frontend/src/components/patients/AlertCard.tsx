import { Badge } from '../ui/Badge';
import type { Alert } from '../../api/client';

interface Props {
  alert: Alert;
  onResolve?: (id: number) => void;
}

function severityIcon(severity: string) {
  if (severity === 'critical') {
    return (
      <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
      </svg>
    );
  }
  if (severity === 'warning') {
    return (
      <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9.303 3.376c.866 1.5-.217 3.374-1.948 3.374H4.645c-1.73 0-2.813-1.874-1.948-3.374L10.051 3.378c.866-1.5 3.032-1.5 3.898 0L21.303 16.126z" />
      </svg>
    );
  }
  return (
    <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M11.25 11.25l.041-.02a.75.75 0 011.063.852l-.708 2.836a.75.75 0 001.063.853l.041-.021M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-9-3.75h.008v.008H12V8.25z" />
    </svg>
  );
}

function severityBg(severity: string) {
  if (severity === 'critical') return 'bg-red-950/50 border-red-900/50';
  if (severity === 'warning') return 'bg-amber-950/50 border-amber-900/50';
  return 'bg-blue-950/50 border-blue-900/50';
}

function severityIconColor(severity: string) {
  if (severity === 'critical') return 'text-red-400';
  if (severity === 'warning') return 'text-amber-400';
  return 'text-blue-400';
}

function cpicBadgeVariant(level?: string): 'concern' | 'caution' | 'safe' | 'neutral' {
  if (!level) return 'neutral';
  if (level === 'A') return 'concern';
  if (level === 'B') return 'caution';
  if (level === 'C') return 'safe';
  return 'neutral';
}

export function AlertCard({ alert, onResolve }: Props) {
  return (
    <div className={`rounded-xl border p-4 flex gap-3 ${severityBg(alert.severity)}`}>
      <span className={`mt-0.5 ${severityIconColor(alert.severity)}`}>
        {severityIcon(alert.severity)}
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap mb-1">
          {alert.gene && (
            <span className="text-sm font-semibold text-white font-mono">{alert.gene}</span>
          )}
          {alert.drug && (
            <>
              <span className="text-gray-600 text-xs">×</span>
              <span className="text-sm font-semibold text-white font-mono">{alert.drug}</span>
            </>
          )}
          {alert.cpic_level && (
            <Badge variant={cpicBadgeVariant(alert.cpic_level)} size="xs">
              CPIC {alert.cpic_level}
            </Badge>
          )}
        </div>
        <p className="text-sm text-gray-300">{alert.message}</p>
        {alert.recommendation && (
          <p className="text-xs text-gray-500 mt-1">{alert.recommendation}</p>
        )}
      </div>
      {onResolve && !alert.resolved && (
        <button
          onClick={() => onResolve(alert.id)}
          className="shrink-0 px-3 py-1 text-xs text-gray-400 hover:text-white rounded-lg border border-gray-700 hover:border-gray-500 transition-colors"
        >
          Resolve
        </button>
      )}
      {alert.resolved && (
        <span className="shrink-0 px-2 py-1 text-xs text-emerald-500 font-medium">Resolved</span>
      )}
    </div>
  );
}
