import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceArea,
  Label,
} from 'recharts';
import type { Molecule } from '../../types';

interface Props {
  molecules: Molecule[];
}

function affinityColor(affinity: number): string {
  // -12 → green, -3 → red
  const t = Math.max(0, Math.min(1, (-affinity - 3) / 9));
  const r = Math.round(239 - t * (239 - 16));
  const g = Math.round(68 + t * (185 - 68));
  const b = Math.round(68 + t * (129 - 68));
  return `rgb(${r},${g},${b})`;
}

interface TooltipPayload {
  payload: {
    name: string;
    logp: number;
    mol_weight: number;
    binding_affinity: number;
    qed_score: number;
  };
}

function CustomTooltip({ active, payload }: { active?: boolean; payload?: TooltipPayload[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-white border border-gray-200 rounded-lg p-3 shadow text-xs font-mono">
      <p className="font-semibold text-gray-900 mb-1">{d.name}</p>
      <p className="text-gray-600">LogP: <span className="text-gray-900">{d.logp.toFixed(2)}</span></p>
      <p className="text-gray-600">MW: <span className="text-gray-900">{d.mol_weight.toFixed(1)} Da</span></p>
      <p className="text-gray-600">Binding: <span className="text-emerald-600">{d.binding_affinity.toFixed(2)}</span></p>
      <p className="text-gray-600">QED: <span className="text-gray-900">{d.qed_score.toFixed(3)}</span></p>
    </div>
  );
}

function CustomDot(props: any) {
  const { cx, cy, payload } = props;
  const r = 4 + payload.qed_score * 8;
  return (
    <circle
      cx={cx}
      cy={cy}
      r={r}
      fill={affinityColor(payload.binding_affinity)}
      fillOpacity={0.8}
      stroke="white"
      strokeWidth={1}
    />
  );
}

export function ChemicalSpacePlot({ molecules }: Props) {
  if (molecules.length === 0) return null;

  const data = molecules.map((m) => ({
    name: m.name,
    logp: m.logp,
    mol_weight: m.mol_weight,
    binding_affinity: m.binding_affinity,
    qed_score: m.qed_score,
  }));

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-5">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-gray-900">Chemical Space</h2>
          <p className="text-xs text-gray-500 mt-0.5">
            LogP vs MW · dot size = QED · color = binding affinity
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs font-mono">
          <span className="flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-red-400 inline-block" /> Weak
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" /> Strong
          </span>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={320}>
        <ScatterChart margin={{ top: 10, right: 20, bottom: 24, left: 10 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          {/* Lipinski drug-like zone overlay */}
          <ReferenceArea
            x1={0}
            x2={5}
            y1={200}
            y2={500}
            fill="#d1fae5"
            fillOpacity={0.35}
            stroke="#6ee7b7"
            strokeWidth={1}
            strokeDasharray="4 3"
          />
          <XAxis
            type="number"
            dataKey="logp"
            domain={[-4, 8]}
            tick={{ fontSize: 10, fill: '#9ca3af' }}
            tickLine={false}
            axisLine={{ stroke: '#e5e7eb' }}
          >
            <Label value="LogP" offset={-8} position="insideBottom" style={{ fontSize: 11, fill: '#6b7280' }} />
          </XAxis>
          <YAxis
            type="number"
            dataKey="mol_weight"
            domain={[100, 700]}
            tick={{ fontSize: 10, fill: '#9ca3af' }}
            tickLine={false}
            axisLine={{ stroke: '#e5e7eb' }}
          >
            <Label value="MW (Da)" angle={-90} position="insideLeft" offset={16} style={{ fontSize: 11, fill: '#6b7280' }} />
          </YAxis>
          <Tooltip content={<CustomTooltip />} cursor={{ stroke: '#e5e7eb' }} />
          <Scatter
            data={data}
            shape={<CustomDot />}
          />
        </ScatterChart>
      </ResponsiveContainer>
      <p className="text-xs text-gray-400 text-center mt-1">
        Green shaded region = Lipinski drug-like space (LogP 0–5, MW 200–500 Da)
      </p>
    </div>
  );
}
