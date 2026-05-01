// Canonical glance table — same columns+rows shape as the CLI + /summary API.
// The whole point is isomorphism: whatever the backend emits here is
// rendered identically by the CLI box-drawing renderer and this component.

export interface SummaryColumn {
  key: string;
  label: string;
  align: 'left' | 'right' | 'center';
  width?: number;
}

export interface SummaryResponse {
  kind: string;
  columns: SummaryColumn[];
  rows: Record<string, string | number | null>[];
  count: number;
  returned: number;
}

interface Props {
  data: SummaryResponse | null;
  loading?: boolean;
  onRowClick?: (shortId: string, row: Record<string, string | number | null>) => void;
  selectedShortId?: string | null;
  emptyMessage?: string;
}

function alignClass(align: string): string {
  if (align === 'right') return 'text-right font-mono';
  if (align === 'center') return 'text-center';
  return 'text-left';
}

// Fixed short-id column detection — every summary row has one of:
// rid / pid / sid / vid as its first column. That's the drill-down handle.
function getShortId(
  row: Record<string, string | number | null>,
  columns: SummaryColumn[],
): string {
  const firstKey = columns[0]?.key;
  if (!firstKey) return '';
  const v = row[firstKey];
  return v != null ? String(v) : '';
}

export function SummaryTable({
  data,
  loading,
  onRowClick,
  selectedShortId,
  emptyMessage = '(no data)',
}: Props) {
  if (loading) {
    return (
      <div className="text-xs text-gray-400 italic p-3">Loading…</div>
    );
  }
  if (!data || data.rows.length === 0) {
    return (
      <div className="text-xs text-gray-400 italic p-3">{emptyMessage}</div>
    );
  }
  return (
    <div
      className="overflow-x-auto overflow-y-auto"
      data-testid={`summary-table-${data.kind}`}
    >
      <table className="w-full text-xs font-mono">
        <thead className="bg-gray-50 sticky top-0 z-10">
          <tr className="border-b border-gray-200">
            {data.columns.map((col) => (
              <th
                key={col.key}
                className={`px-2 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-gray-500 ${alignClass(col.align)}`}
                style={col.width ? { minWidth: `${col.width * 7}px` } : undefined}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row, i) => {
            const shortId = getShortId(row, data.columns);
            const isSelected = shortId && shortId === selectedShortId;
            return (
              <tr
                key={`${shortId}-${i}`}
                onClick={() => onRowClick && shortId && onRowClick(shortId, row)}
                className={`border-t border-gray-100 ${
                  onRowClick ? 'cursor-pointer hover:bg-blue-50' : ''
                } ${isSelected ? 'bg-blue-50' : ''}`}
                data-testid={`summary-row-${shortId}`}
              >
                {data.columns.map((col) => (
                  <td
                    key={col.key}
                    className={`px-2 py-1 ${alignClass(col.align)} ${
                      col.key === 'rid' || col.key === 'pid' || col.key === 'sid' || col.key === 'vid'
                        ? 'text-blue-700 font-semibold'
                        : 'text-gray-700'
                    }`}
                  >
                    {row[col.key] ?? ''}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="px-2 py-1 text-[10px] text-gray-400 font-mono border-t border-gray-100">
        showing {data.returned} / {data.count}
      </div>
    </div>
  );
}
