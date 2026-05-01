import { useState, useMemo } from 'react';
import {
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
  Legend,
  Tooltip,
} from 'recharts';
import type { Molecule } from '../../types';

interface Props {
  molecules: Molecule[];
}

const COLORS = ['#10b981', '#3b82f6', '#f59e0b', '#8b5cf6'];

function normalize(value: number, min: number, max: number): number {
  return Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100));
}

function getMolAxes(mol: Molecule) {
  const admet = mol.admet_profile;
  return {
    QED: Math.round(mol.qed_score * 100),
    'Synth. Ease': Math.round(normalize(10 - mol.sa_score, 0, 9) * 100) / 100, // inverted: lower SA = easier
    'Binding': Math.round(normalize(-mol.binding_affinity, 3, 13) * 100) / 100,
    'hERG Safety': admet ? Math.round((1 - admet.herg_inhibitor) * 100) : 50,
    'Bioavail.': admet ? Math.round(admet.bioavailability * 100) : 50,
  };
}

export function CandidateComparison({ molecules }: Props) {
  const top4 = useMemo(
    () => [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 4),
    [molecules],
  );

  const [enabled, setEnabled] = useState<Record<string, boolean>>(
    Object.fromEntries(top4.map((m) => [m.name, true])),
  );

  const axes = ['QED', 'Synth. Ease', 'Binding', 'hERG Safety', 'Bioavail.'];

  const chartData = axes.map((axis) => {
    const entry: Record<string, string | number> = { axis };
    top4.forEach((mol) => {
      const vals = getMolAxes(mol);
      entry[mol.name] = vals[axis as keyof ReturnType<typeof getMolAxes>] ?? 0;
    });
    return entry;
  });

  const activeMols = top4.filter((m) => enabled[m.name]);

  if (molecules.length === 0) return null;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-5">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-gray-900">Candidate Comparison</h2>
          <p className="text-xs text-gray-500 mt-0.5">Radar chart — top 4 candidates overlaid</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {top4.map((mol, i) => (
            <button
              key={mol.name}
              onClick={() =>
                setEnabled((prev) => ({ ...prev, [mol.name]: !prev[mol.name] }))
              }
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono border transition-all ${
                enabled[mol.name]
                  ? 'border-transparent text-white'
                  : 'border-gray-200 text-gray-400 bg-white'
              }`}
              style={enabled[mol.name] ? { backgroundColor: COLORS[i] } : {}}
            >
              <span
                className="w-2 h-2 rounded-full inline-block"
                style={{ backgroundColor: COLORS[i] }}
              />
              {mol.name}
            </button>
          ))}
        </div>
      </div>

      <ResponsiveContainer width="100%" height={320}>
        <RadarChart data={chartData} margin={{ top: 10, right: 30, bottom: 10, left: 30 }}>
          <PolarGrid stroke="#e5e7eb" />
          <PolarAngleAxis
            dataKey="axis"
            tick={{ fontSize: 11, fill: '#6b7280' }}
          />
          <PolarRadiusAxis
            angle={90}
            domain={[0, 100]}
            tick={{ fontSize: 9, fill: '#d1d5db' }}
            tickCount={4}
          />
          <Tooltip
            contentStyle={{
              fontSize: 11,
              background: 'white',
              border: '1px solid #e5e7eb',
              borderRadius: 8,
            }}
          />
          {activeMols.map((mol) => {
            const colorIdx = top4.findIndex((m) => m.name === mol.name);
            return (
              <Radar
                key={mol.name}
                name={mol.name}
                dataKey={mol.name}
                stroke={COLORS[colorIdx]}
                fill={COLORS[colorIdx]}
                fillOpacity={0.12}
                strokeWidth={2}
              />
            );
          })}
          {activeMols.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
        </RadarChart>
      </ResponsiveContainer>
      <p className="text-xs text-gray-400 text-center mt-1">All axes normalized 0–100. Higher = better.</p>
    </div>
  );
}
