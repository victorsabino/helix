import DOMPurify from 'dompurify';

interface Props {
  svgA: string;
  svgB: string;
  sharedAtoms: number;
  removedAtoms: number;
  addedAtoms: number;
  labelA?: string;
  labelB?: string;
}

// Side-by-side atom-level diff between two iterations. SVGs are sanitized
// via DOMPurify before rendering since they come from the backend as raw
// markup. Legend is mandatory per the colorblind-safe visualization rule.
export function DiffCard({
  svgA,
  svgB,
  sharedAtoms,
  removedAtoms,
  addedAtoms,
  labelA = 'Before',
  labelB = 'After',
}: Props) {
  const cleanA = DOMPurify.sanitize(svgA, { USE_PROFILES: { svg: true, svgFilters: true } });
  const cleanB = DOMPurify.sanitize(svgB, { USE_PROFILES: { svg: true, svgFilters: true } });
  return (
    <div
      className="border border-gray-200 rounded-lg bg-white my-2"
      role="region"
      aria-label="Molecule diff"
    >
      <div className="border-b border-gray-200 px-3 py-2 flex items-center justify-between">
        <span className="text-xs font-semibold text-gray-600 uppercase tracking-wider">
          Iteration diff
        </span>
        <span className="text-xs text-gray-500 font-mono">
          shared {sharedAtoms} · removed {removedAtoms} · added {addedAtoms}
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 p-2">
        <div>
          <div className="text-[10px] font-mono uppercase tracking-wider text-gray-400 mb-1">
            {labelA}
          </div>
          <div
            className="bg-gray-50 rounded border border-gray-100 flex items-center justify-center"
            dangerouslySetInnerHTML={{ __html: cleanA }}
            aria-label={`${labelA} molecule structure`}
          />
        </div>
        <div>
          <div className="text-[10px] font-mono uppercase tracking-wider text-gray-400 mb-1">
            {labelB}
          </div>
          <div
            className="bg-gray-50 rounded border border-gray-100 flex items-center justify-center"
            dangerouslySetInnerHTML={{ __html: cleanB }}
            aria-label={`${labelB} molecule structure`}
          />
        </div>
      </div>
      <div className="px-3 py-2 border-t border-gray-100 flex items-center gap-4 text-[10px] text-gray-600">
        <span className="flex items-center gap-1.5">
          <span
            className="w-3 h-3 rounded"
            style={{ backgroundColor: '#3b82f6', opacity: 0.45 }}
            aria-hidden="true"
          />
          Shared (MCS)
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="w-3 h-3 rounded"
            style={{ backgroundColor: '#f97316', opacity: 0.55 }}
            aria-hidden="true"
          />
          Removed
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="w-3 h-3 rounded"
            style={{ backgroundColor: '#f59e0b', opacity: 0.55 }}
            aria-hidden="true"
          />
          Added
        </span>
      </div>
    </div>
  );
}
