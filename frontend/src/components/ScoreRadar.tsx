import {
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import type { Molecule } from '../types';

interface Props {
  molecule: Molecule | null;
}

function normalize(value: number, min: number, max: number) {
  return Math.max(0, Math.min(1, (value - min) / (max - min)));
}

/**
 * Drug Score Radar — 5-axis spider for drug-likeness properties.
 * ADMET safety is handled by the separate ADMETRadar component.
 */
export function ScoreRadar({ molecule }: Props) {
  if (!molecule) {
    return (
      <div className="bg-white border border-gray-200 rounded-xl flex items-center justify-center h-64">
        <p className="text-gray-400 text-sm font-mono">Select a molecule to view scores</p>
      </div>
    );
  }

  const data = [
    {
      axis: 'QED',
      value: Math.round(normalize(molecule.qed_score, 0, 1) * 100),
    },
    {
      axis: 'Synthesiz.',
      value: Math.round(normalize(10 - molecule.sa_score, 0, 9) * 100),
    },
    {
      axis: 'Binding',
      value: Math.round(normalize(-molecule.binding_affinity, 4, 12) * 100),
    },
    {
      axis: 'Drug-like',
      value: molecule.lipinski_pass ? 80 : 30,
    },
    {
      axis: 'LogP',
      // Optimal LogP is ~2-3; penalize deviation from 2.5
      value: Math.round(normalize(Math.abs(molecule.logp - 2.5), 0, 5) * -100 + 100),
    },
  ];

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4">
      <div className="px-1 pb-2">
        <h3 className="text-xs font-mono text-gray-500 uppercase tracking-widest">Drug Score</h3>
        <p className="text-sm text-gray-900 mt-0.5 font-medium">{molecule.name}</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <RadarChart data={data}>
          <PolarGrid stroke="#e5e7eb" />
          <PolarAngleAxis
            dataKey="axis"
            tick={{ fill: '#6b7280', fontSize: 11, fontFamily: 'monospace' }}
          />
          <Radar
            name={molecule.name}
            dataKey="value"
            stroke="#10b981"
            fill="#10b981"
            fillOpacity={0.2}
            strokeWidth={2}
          />
          <Tooltip
            contentStyle={{ backgroundColor: '#fff', border: '1px solid #e5e7eb', borderRadius: 8 }}
            labelStyle={{ color: '#6b7280', fontFamily: 'monospace', fontSize: 12 }}
            itemStyle={{ color: '#10b981' }}
            formatter={(v: number) => [`${v}/100`, '']}
          />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
