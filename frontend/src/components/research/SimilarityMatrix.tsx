import { useState, useEffect } from 'react';
import { getSimilarityMatrix } from '../../api/client';

// ─── Color interpolation ──────────────────────────────────────────────────────

function cellColor(value: number): string {
  if (value >= 0.9) return '#10b981'; // emerald-500
  if (value >= 0.8) return '#34d399'; // emerald-400
  if (value >= 0.7) return '#6ee7b7'; // emerald-300
  if (value >= 0.6) return '#fcd34d'; // amber-300
  if (value >= 0.5) return '#fde68a'; // amber-200
  return '#f3f4f6'; // gray-100
}

function textColor(value: number): string {
  return value >= 0.7 ? '#fff' : '#374151';
}

// ─── Component ────────────────────────────────────────────────────────────────

interface SimilarityMatrixProps {
  projectId: string;
}

export function SimilarityMatrix({ projectId }: SimilarityMatrixProps) {
  const [names, setNames] = useState<string[]>([]);
  const [matrix, setMatrix] = useState<number[][]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [hovered, setHovered] = useState<{ i: number; j: number } | null>(null);

  useEffect(() => {
    if (!projectId) return;
    setLoading(true);
    getSimilarityMatrix(projectId)
      .then((res) => {
        if (res.error && !res.names.length) {
          setError(res.error);
        } else {
          setNames(res.names);
          setMatrix(res.matrix);
        }
      })
      .catch(() => setError('Failed to load similarity matrix'))
      .finally(() => setLoading(false));
  }, [projectId]);

  if (loading) {
    return (
      <div className="bg-white border border-gray-200 rounded-xl p-6">
        <h3 className="text-sm font-semibold text-gray-900 mb-3">Similarity Matrix</h3>
        <div className="h-32 flex items-center justify-center text-sm text-gray-400">Loading…</div>
      </div>
    );
  }

  if (error || names.length < 2) {
    return (
      <div className="bg-white border border-gray-200 rounded-xl p-6">
        <h3 className="text-sm font-semibold text-gray-900 mb-2">Similarity Matrix</h3>
        <p className="text-sm text-gray-400">{error || 'Need at least 2 molecules with valid SMILES'}</p>
      </div>
    );
  }

  const n = names.length;
  const cellSize = Math.max(20, Math.min(36, Math.floor(360 / n)));
  const labelWidth = 80;

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-gray-900">Similarity Matrix</h3>
        <div className="flex items-center gap-3 text-[10px] text-gray-400">
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm inline-block" style={{ background: '#10b981' }} /> &gt;0.8
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm inline-block" style={{ background: '#fcd34d' }} /> 0.5–0.8
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-3 rounded-sm inline-block" style={{ background: '#f3f4f6' }} /> &lt;0.5
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <div style={{ display: 'inline-block' }}>
          {/* Column headers */}
          <div style={{ display: 'flex', marginLeft: labelWidth }}>
            {names.map((name, j) => (
              <div
                key={j}
                style={{
                  width: cellSize,
                  height: 60,
                  display: 'flex',
                  alignItems: 'flex-end',
                  justifyContent: 'center',
                  paddingBottom: 4,
                }}
              >
                <span
                  style={{
                    fontSize: 9,
                    color: '#6b7280',
                    writingMode: 'vertical-rl',
                    transform: 'rotate(180deg)',
                    whiteSpace: 'nowrap',
                    maxHeight: 56,
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {name.length > 10 ? name.slice(0, 9) + '…' : name}
                </span>
              </div>
            ))}
          </div>

          {/* Rows */}
          {matrix.map((row, i) => (
            <div key={i} style={{ display: 'flex', alignItems: 'center' }}>
              {/* Row label */}
              <div
                style={{
                  width: labelWidth,
                  fontSize: 9,
                  color: '#6b7280',
                  paddingRight: 4,
                  textAlign: 'right',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {names[i].length > 12 ? names[i].slice(0, 11) + '…' : names[i]}
              </div>

              {/* Cells */}
              {row.map((value, j) => (
                <div
                  key={j}
                  onMouseEnter={() => setHovered({ i, j })}
                  onMouseLeave={() => setHovered(null)}
                  title={`${names[i]} vs ${names[j]}: ${value.toFixed(3)}`}
                  style={{
                    width: cellSize,
                    height: cellSize,
                    backgroundColor: cellColor(value),
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'default',
                    border: hovered?.i === i && hovered?.j === j ? '1px solid #374151' : '1px solid transparent',
                    boxSizing: 'border-box',
                    transition: 'border-color 0.1s',
                    borderRadius: 2,
                    margin: 1,
                  }}
                >
                  {cellSize >= 28 && (
                    <span style={{ fontSize: 8, fontWeight: 600, color: textColor(value) }}>
                      {value.toFixed(2).replace('0.', '.')}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>

      {/* Hover tooltip */}
      {hovered && (
        <div className="mt-3 text-xs text-gray-600 bg-gray-50 border border-gray-100 rounded-lg px-3 py-1.5">
          <span className="font-medium">{names[hovered.i]}</span>
          {' vs '}
          <span className="font-medium">{names[hovered.j]}</span>
          {' — Tanimoto: '}
          <span className="font-semibold text-gray-900">{matrix[hovered.i][hovered.j].toFixed(3)}</span>
        </div>
      )}
    </div>
  );
}
