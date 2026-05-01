import type { Molecule, ADMETProfile } from '../../types';

interface Props {
  molecules: Molecule[];
  onSelect?: (mol: Molecule) => void;
  selected?: Molecule | null;
}

const COLUMNS: { key: keyof ADMETProfile; label: string; type: 'tox' | 'good' }[] = [
  { key: 'herg_inhibitor', label: 'hERG', type: 'tox' },
  { key: 'ames_mutagenicity', label: 'AMES', type: 'tox' },
  { key: 'dili_risk', label: 'DILI', type: 'tox' },
  { key: 'bioavailability', label: 'BioAv', type: 'good' },
  { key: 'bbb_penetration', label: 'BBB', type: 'good' },
  { key: 'cyp3a4_inhibitor', label: 'CYP3A4', type: 'tox' },
  { key: 'clinical_toxicity', label: 'ClinTox', type: 'tox' },
  { key: 'carcinogenicity', label: 'Carc', type: 'tox' },
];

function cellClass(value: number, type: 'tox' | 'good'): string {
  if (type === 'tox') {
    if (value < 0.3) return 'bg-blue-100 text-blue-800';
    if (value < 0.6) return 'bg-amber-100 text-amber-800';
    return 'bg-orange-100 text-orange-800';
  } else {
    if (value > 0.7) return 'bg-blue-100 text-blue-800';
    if (value > 0.4) return 'bg-amber-100 text-amber-800';
    return 'bg-orange-100 text-orange-800';
  }
}

export function SafetyHeatmap({ molecules, onSelect, selected }: Props) {
  const top15 = [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 15);
  const hasSomeAdmet = top15.some((m) => m.admet_profile);

  if (!hasSomeAdmet || top15.length === 0) return null;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
      <div className="px-5 py-3 border-b border-gray-200">
        <h2 className="text-sm font-semibold text-gray-900">Safety Heatmap</h2>
        <p className="text-xs text-gray-500 mt-0.5">Top 15 candidates × ADMET properties</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs font-mono">
          <thead>
            <tr className="bg-gray-50 border-b border-gray-200">
              <th className="text-left px-3 py-2 font-medium text-gray-600 min-w-[120px]">
                Molecule
              </th>
              {COLUMNS.map((col) => (
                <th key={col.key} className="px-2 py-2 font-medium text-gray-600 text-center whitespace-nowrap">
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {top15.map((mol) => {
              const isSelected = selected?.name === mol.name;
              return (
                <tr
                  key={mol.name}
                  onClick={() => onSelect?.(mol)}
                  className={`border-b border-gray-100 cursor-pointer transition-colors ${
                    isSelected ? 'bg-blue-50' : 'hover:bg-gray-50'
                  }`}
                >
                  <td className="px-3 py-1.5 text-gray-700 truncate max-w-[130px]">
                    <span className="text-gray-400 mr-1">#{mol.rank}</span>
                    {mol.name}
                  </td>
                  {COLUMNS.map((col) => {
                    const val = mol.admet_profile?.[col.key] as number | undefined;
                    if (val == null) {
                      return (
                        <td key={col.key} className="px-2 py-1.5 text-center text-gray-300">
                          —
                        </td>
                      );
                    }
                    return (
                      <td
                        key={col.key}
                        className={`px-2 py-1.5 text-center tabular-nums ${cellClass(val, col.type)}`}
                      >
                        {val.toFixed(2)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="px-5 py-2 border-t border-gray-100 flex items-center gap-4 text-xs text-gray-500">
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-blue-100 border border-blue-200 inline-block" /> Low risk</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-amber-100 border border-amber-200 inline-block" /> Moderate</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-orange-100 border border-orange-200 inline-block" /> High risk</span>
        <span className="ml-auto">Click row to select</span>
      </div>
    </div>
  );
}
