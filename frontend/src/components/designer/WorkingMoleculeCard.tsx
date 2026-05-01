import { getMolSvgUrl } from '../../api/client';
import type { Iteration, GoalCheck } from '../../types/designer';

interface Props {
  smiles: string;
  iteration: Iteration | null;
  goalCheck: GoalCheck | null;
  scoreDelta: { delta: number; direction: 'up' | 'down' | 'flat' };
  onSlashCommand: (cmd: string) => void;
  onClear: () => void;
  hasIterations: boolean;
}

const QUICK_ACTIONS = [
  { cmd: 'score', label: 'Score', requiresSmiles: true },
  { cmd: 'iterate', label: 'Iterate', requiresSmiles: true },
  { cmd: 'admet', label: 'ADMET', requiresSmiles: true },
  { cmd: 'explain', label: 'Explain', requiresSmiles: true },
  { cmd: 'save', label: 'Save', requiresSmiles: true, requiresIterations: true },
];

export function WorkingMoleculeCard({
  smiles,
  iteration,
  goalCheck,
  scoreDelta,
  onSlashCommand,
  onClear,
  hasIterations,
}: Props) {
  if (!smiles) {
    return (
      <div className="border-b border-gray-200 bg-white px-4 py-3">
        <p className="text-xs text-gray-400 text-center italic">
          No working molecule yet — type a description to generate one or use the sketcher
        </p>
      </div>
    );
  }

  const score = iteration?.scores.composite ?? 0;
  const props = iteration?.scores;

  const arrowColor = {
    up: 'text-blue-600',
    down: 'text-orange-500',
    flat: 'text-gray-400',
  }[scoreDelta.direction];

  const arrowChar = {
    up: '\u2191',
    down: '\u2193',
    flat: '\u2192',
  }[scoreDelta.direction];

  return (
    <div className="border-b border-gray-200 bg-white px-4 py-3">
      <div className="flex items-start gap-4">
        {/* Structure */}
        <img
          src={getMolSvgUrl(smiles, 100, 100)}
          alt="Working molecule"
          className="w-20 h-20 rounded-lg border border-gray-200 bg-white shrink-0"
        />

        {/* Info */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <p className="text-sm font-mono font-semibold text-gray-900 truncate">
              {iteration ? `Iteration #${iteration.id.slice(-4)}` : 'Working molecule'}
            </p>
            {iteration?.starred && <span className="text-xs">{'\u2B50'}</span>}
            <button
              onClick={onClear}
              className="ml-auto text-[10px] text-gray-400 hover:text-red-500"
              aria-label="Clear molecule"
            >
              Clear
            </button>
          </div>

          {/* Properties row */}
          {props && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] font-mono text-gray-600 mb-1.5">
              <span>MW <span className="text-gray-900">{props.mol_weight.toFixed(0)}</span></span>
              <span>QED <span className="text-gray-900">{props.qed.toFixed(3)}</span></span>
              <span>SA <span className="text-gray-900">{props.sa.toFixed(1)}</span></span>
              <span>LogP <span className="text-gray-900">{props.logp.toFixed(2)}</span></span>
              {props.binding_affinity != null && (
                <span>Vina <span className="text-gray-900">{props.binding_affinity.toFixed(2)}</span></span>
              )}
              <span className={props.lipinski ? 'text-blue-600' : 'text-orange-500'}>
                {props.lipinski ? 'Lipinski \u2713' : 'Lipinski \u2717'}
              </span>
            </div>
          )}

          {/* Goal status + score */}
          <div className="flex items-center gap-2 text-xs">
            {goalCheck && goalCheck.total > 0 && (
              <span className="flex items-center gap-1">
                <span className="text-gray-400">Goal:</span>
                <span className="font-mono text-gray-700">
                  {goalCheck.satisfied}/{goalCheck.total}
                </span>
                <span className="flex gap-0.5 font-mono">
                  {goalCheck.items.filter(i => i.status !== 'indeterminate').map((item, i) => (
                    <span
                      key={i}
                      title={`${item.label}: ${item.status}`}
                      className={item.status === 'pass' ? 'text-blue-600' : 'text-orange-500'}
                    >
                      {item.status === 'pass' ? '\u2713' : '\u2717'}
                    </span>
                  ))}
                </span>
              </span>
            )}
            <span className="ml-auto flex items-center gap-1 font-mono">
              <span className="text-gray-400">Score</span>
              <span className="font-semibold text-gray-900">{score.toFixed(3)}</span>
              {scoreDelta.direction !== 'flat' && (
                <span className={arrowColor}>
                  {arrowChar}{Math.abs(scoreDelta.delta).toFixed(3)}
                </span>
              )}
            </span>
          </div>
        </div>
      </div>

      {/* Quick action bar */}
      <div className="flex flex-wrap gap-1.5 mt-3 pt-3 border-t border-gray-100">
        {QUICK_ACTIONS.map((a) => {
          const disabled =
            (a.requiresSmiles && !smiles) ||
            (a.requiresIterations && !hasIterations);
          return (
            <button
              key={a.cmd}
              disabled={disabled}
              onClick={() => onSlashCommand(`/${a.cmd}`)}
              className={`text-[11px] px-2 py-1 rounded-md font-mono ${
                disabled
                  ? 'bg-gray-50 text-gray-300 cursor-not-allowed'
                  : 'bg-gray-100 hover:bg-gray-200 text-gray-700'
              }`}
              title={`/${a.cmd}`}
            >
              /{a.cmd}
            </button>
          );
        })}
      </div>
    </div>
  );
}
