import { useMemo } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceArea,
  ResponsiveContainer,
} from 'recharts';
import type { Molecule } from '../../types';

interface Props {
  molecules: Molecule[];
}

function buildBins(
  values: number[],
  min: number,
  max: number,
  step: number,
  drugMin: number,
  drugMax: number,
): { label: string; count: number; inZone: boolean }[] {
  const bins: { label: string; count: number; inZone: boolean }[] = [];
  for (let start = min; start < max; start += step) {
    const end = start + step;
    const count = values.filter((v) => v >= start && v < end).length;
    const inZone = start >= drugMin && end <= drugMax + step;
    bins.push({
      label: start % 1 === 0 ? String(start) : start.toFixed(1),
      count,
      inZone,
    });
  }
  return bins;
}

function MiniHistogram({
  title,
  data,
  color,
  drugZoneLabel,
}: {
  title: string;
  data: { label: string; count: number; inZone: boolean }[];
  color: string;
  drugZoneLabel: string;
}) {
  const zoneIndices = data
    .map((d, i) => (d.inZone ? i : -1))
    .filter((i) => i >= 0);
  const zoneStart = zoneIndices.length ? data[zoneIndices[0]].label : null;
  const zoneEnd = zoneIndices.length ? data[zoneIndices[zoneIndices.length - 1]].label : null;

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4 shadow-sm">
      <div className="flex items-start justify-between mb-3">
        <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
        {zoneStart && zoneEnd && (
          <span className="text-xs text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full">
            {drugZoneLabel}
          </span>
        )}
      </div>
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          {zoneStart && zoneEnd && (
            <ReferenceArea
              x1={zoneStart}
              x2={zoneEnd}
              fill="#d1fae5"
              fillOpacity={0.6}
              strokeOpacity={0}
            />
          )}
          <XAxis
            dataKey="label"
            tick={{ fontSize: 9, fill: '#9ca3af' }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis tick={{ fontSize: 9, fill: '#9ca3af' }} tickLine={false} axisLine={false} />
          <Tooltip
            contentStyle={{
              fontSize: 11,
              background: 'white',
              border: '1px solid #e5e7eb',
              borderRadius: 8,
              boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
            }}
            cursor={{ fill: '#f9fafb' }}
            formatter={(v) => [v, 'Count']}
          />
          <Bar dataKey="count" fill={color} radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PropertyDistributions({ molecules }: Props) {
  const { mwData, logpData, qedData, affinityData } = useMemo(() => {
    const mws = molecules.map((m) => m.mol_weight);
    const logps = molecules.map((m) => m.logp);
    const qeds = molecules.map((m) => m.qed_score);
    const affinities = molecules.map((m) => m.binding_affinity);

    return {
      mwData: buildBins(mws, 100, 700, 50, 200, 500),
      logpData: buildBins(logps, -4, 7, 1, 0, 5),
      qedData: buildBins(qeds, 0, 1.0, 0.1, 0.5, 1.0),
      affinityData: buildBins(affinities, -13, -3, 1, -12, -6),
    };
  }, [molecules]);

  if (molecules.length === 0) return null;

  return (
    <div>
      <h2 className="text-sm font-semibold text-gray-900 mb-3">Property Distributions</h2>
      <div className="grid grid-cols-2 gap-4">
        <MiniHistogram
          title="Molecular Weight (Da)"
          data={mwData}
          color="#10b981"
          drugZoneLabel="200–500 Da"
        />
        <MiniHistogram
          title="LogP (Lipophilicity)"
          data={logpData}
          color="#10b981"
          drugZoneLabel="0–5"
        />
        <MiniHistogram
          title="QED Score"
          data={qedData}
          color="#10b981"
          drugZoneLabel=">0.5"
        />
        <MiniHistogram
          title="Binding Affinity (kcal/mol)"
          data={affinityData}
          color="#10b981"
          drugZoneLabel="<−6"
        />
      </div>
    </div>
  );
}
