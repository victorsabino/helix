import { useState, useMemo } from 'react';
import { ScatterChart, Scatter, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine, CartesianGrid } from 'recharts';
import type { Molecule } from '../../types';
import { getMolSvgUrl } from '../../api/client';

interface Props {
  molecules: Molecule[];
}

type AxisKey = 'binding_affinity' | 'qed_score' | 'sa_score' | 'mol_weight' | 'logp';
type ColorKey = 'safety' | 'composite_score' | 'lipinski' | 'rank';

const AXIS_OPTIONS: { key: AxisKey; label: string; unit?: string; betterDir: 'low' | 'high' }[] = [
  { key: 'binding_affinity', label: 'Binding Affinity', unit: 'kcal/mol', betterDir: 'low' },
  { key: 'qed_score', label: 'QED', betterDir: 'high' },
  { key: 'sa_score', label: 'SA Score', betterDir: 'low' },
  { key: 'mol_weight', label: 'MW', unit: 'Da', betterDir: 'low' },
  { key: 'logp', label: 'LogP', betterDir: 'low' },
];

const COLOR_OPTIONS: { key: ColorKey; label: string }[] = [
  { key: 'safety', label: 'Safety' },
  { key: 'composite_score', label: 'Composite' },
  { key: 'lipinski', label: 'Lipinski' },
  { key: 'rank', label: 'Rank' },
];

/**
 * Compute Pareto front: molecules where no other molecule is better on ALL objectives.
 * "Better" direction depends on axis config.
 */
function computePareto(
  molecules: Molecule[],
  xKey: AxisKey, xDir: 'low' | 'high',
  yKey: AxisKey, yDir: 'low' | 'high',
): Set<number> {
  const dominated = new Set<number>();

  for (let i = 0; i < molecules.length; i++) {
    if (dominated.has(i)) continue;
    for (let j = 0; j < molecules.length; j++) {
      if (i === j || dominated.has(j)) continue;
      const a = molecules[i];
      const b = molecules[j];

      const ax = (a as any)[xKey] as number;
      const ay = (a as any)[yKey] as number;
      const bx = (b as any)[xKey] as number;
      const by = (b as any)[yKey] as number;

      // Does b dominate a? (b is at least as good on both, strictly better on one)
      const bBetterX = xDir === 'low' ? bx <= ax : bx >= ax;
      const bBetterY = yDir === 'low' ? by <= ay : by >= ay;
      const bStrictX = xDir === 'low' ? bx < ax : bx > ax;
      const bStrictY = yDir === 'low' ? by < ay : by > ay;

      if (bBetterX && bBetterY && (bStrictX || bStrictY)) {
        dominated.add(i);
        break;
      }
    }
  }

  const pareto = new Set<number>();
  for (let i = 0; i < molecules.length; i++) {
    if (!dominated.has(i)) pareto.add(i);
  }
  return pareto;
}

function getSafetyColor(mol: Molecule): string {
  const admet = mol.admet_profile;
  if (!admet) return '#94a3b8';
  const herg = admet.herg_inhibitor ?? 0;
  const ames = admet.ames_mutagenicity ?? 0;
  const dili = admet.dili_risk ?? 0;
  if (herg > 0.5 || ames > 0.5) return '#f97316'; // orange — danger
  if (herg > 0.3 || dili > 0.5) return '#f59e0b'; // amber — caution
  return '#3b82f6'; // blue — safe
}

function getColorForMol(mol: Molecule, colorBy: ColorKey, maxRank: number): string {
  switch (colorBy) {
    case 'safety':
      return getSafetyColor(mol);
    case 'composite_score': {
      const cs = (mol as any).composite_score ?? 0.5;
      const t = Math.max(0, Math.min(1, cs));
      // t=0 → Orange (bad), t=0.5 → Gray (neutral), t=1 → Blue (good)
      if (t < 0.5) {
        const u = t * 2;
        const r = Math.round(249 + (148 - 249) * u);
        const g = Math.round(115 + (163 - 115) * u);
        const b = Math.round(22 + (184 - 22) * u);
        return `rgb(${r},${g},${b})`;
      } else {
        const u = (t - 0.5) * 2;
        const r = Math.round(148 + (59 - 148) * u);
        const g = Math.round(163 + (130 - 163) * u);
        const b = Math.round(184 + (246 - 184) * u);
        return `rgb(${r},${g},${b})`;
      }
    }
    case 'lipinski':
      return mol.lipinski_pass ? '#3b82f6' : '#f97316';
    case 'rank': {
      const t = 1 - (mol.rank - 1) / Math.max(1, maxRank - 1);
      // Blue (good/high rank) → Orange (bad/low rank)
      const r = Math.round(59 + (249 - 59) * (1 - t));
      const g = Math.round(130 + (115 - 130) * (1 - t));
      const b = Math.round(246 + (22 - 246) * (1 - t));
      return `rgb(${r},${g},${b})`;
    }
    default:
      return '#94a3b8';
  }
}

export function ParetoTab({ molecules }: Props) {
  const [xAxis, setXAxis] = useState<AxisKey>('binding_affinity');
  const [yAxis, setYAxis] = useState<AxisKey>('qed_score');
  const [colorBy, setColorBy] = useState<ColorKey>('safety');
  const [showPareto, setShowPareto] = useState(true);
  const [selected, setSelected] = useState<number | null>(null);

  const xDef = AXIS_OPTIONS.find((a) => a.key === xAxis)!;
  const yDef = AXIS_OPTIONS.find((a) => a.key === yAxis)!;

  const paretoSet = useMemo(
    () => computePareto(molecules, xAxis, xDef.betterDir, yAxis, yDef.betterDir),
    [molecules, xAxis, yAxis, xDef.betterDir, yDef.betterDir]
  );

  const maxRank = molecules.length;

  const chartData = useMemo(
    () => molecules.map((mol, i) => ({
      x: (mol as any)[xAxis] as number,
      y: (mol as any)[yAxis] as number,
      mol,
      index: i,
      isPareto: paretoSet.has(i),
    })),
    [molecules, xAxis, yAxis, paretoSet]
  );

  // Sort so Pareto points render on top
  const sortedData = useMemo(
    () => [...chartData].sort((a, b) => (a.isPareto ? 1 : 0) - (b.isPareto ? 1 : 0)),
    [chartData]
  );

  // Pareto frontier line (sorted by x)
  const paretoLine = useMemo(() => {
    const pts = chartData.filter((d) => d.isPareto);
    return pts.sort((a, b) => a.x - b.x);
  }, [chartData]);

  const activeMol = selected != null ? molecules[selected] : null;

  return (
    <div className="flex flex-col gap-4 py-6">
      {/* Header */}
      <div>
        <h2 className="text-sm font-semibold text-gray-700">Multi-Objective Optimization</h2>
        <p className="text-xs text-gray-400 mt-0.5">
          Pareto front shows molecules where no other candidate is better on <em>both</em> axes.
          These are the optimal tradeoffs — improving one property requires sacrificing the other.
        </p>
      </div>

      {/* Controls */}
      <div className="flex flex-wrap gap-4 items-end">
        {/* X axis */}
        <div>
          <label className="text-xs text-gray-400 font-mono block mb-1">X axis</label>
          <select
            value={xAxis}
            onChange={(e) => setXAxis(e.target.value as AxisKey)}
            className="text-xs font-mono px-2 py-1.5 rounded-lg border border-gray-200 bg-white text-gray-700"
          >
            {AXIS_OPTIONS.map((a) => (
              <option key={a.key} value={a.key}>{a.label}</option>
            ))}
          </select>
        </div>

        {/* Y axis */}
        <div>
          <label className="text-xs text-gray-400 font-mono block mb-1">Y axis</label>
          <select
            value={yAxis}
            onChange={(e) => setYAxis(e.target.value as AxisKey)}
            className="text-xs font-mono px-2 py-1.5 rounded-lg border border-gray-200 bg-white text-gray-700"
          >
            {AXIS_OPTIONS.map((a) => (
              <option key={a.key} value={a.key}>{a.label}</option>
            ))}
          </select>
        </div>

        {/* Color */}
        <div>
          <label className="text-xs text-gray-400 font-mono block mb-1">Color by</label>
          <div className="flex gap-1">
            {COLOR_OPTIONS.map((c) => (
              <button
                key={c.key}
                onClick={() => setColorBy(c.key)}
                className={`px-2 py-1 rounded text-xs font-mono border transition-colors ${
                  colorBy === c.key ? 'bg-gray-100 border-gray-300 text-gray-700' : 'border-gray-200 text-gray-400'
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>

        {/* Pareto toggle */}
        <button
          onClick={() => setShowPareto((v) => !v)}
          className={`px-3 py-1.5 rounded-lg text-xs font-mono border transition-colors ${
            showPareto ? 'bg-blue-50 border-blue-300 text-blue-700' : 'border-gray-200 text-gray-400'
          }`}
        >
          {showPareto ? `Pareto front (${paretoSet.size})` : 'Show Pareto'}
        </button>
      </div>

      {/* Chart + detail */}
      <div className="flex gap-4">
        <div className="flex-1 border border-gray-200 rounded-xl bg-white p-4 shadow-sm">
          <ResponsiveContainer width="100%" height={480}>
            <ScatterChart margin={{ top: 20, right: 20, bottom: 40, left: 50 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" />
              <XAxis
                type="number"
                dataKey="x"
                name={xDef.label}
                tick={{ fill: '#374151', fontSize: 12, fontFamily: 'monospace' }}
                label={{ value: `${xDef.label}${xDef.unit ? ` (${xDef.unit})` : ''}`, position: 'bottom', offset: 15, style: { fill: '#6b7280', fontSize: 11, fontFamily: 'monospace' } }}
              />
              <YAxis
                type="number"
                dataKey="y"
                name={yDef.label}
                tick={{ fill: '#374151', fontSize: 12, fontFamily: 'monospace' }}
                label={{ value: `${yDef.label}${yDef.unit ? ` (${yDef.unit})` : ''}`, angle: -90, position: 'insideLeft', offset: -35, style: { fill: '#6b7280', fontSize: 11, fontFamily: 'monospace' } }}
              />
              <Tooltip
                content={({ payload }) => {
                  if (!payload?.[0]) return null;
                  const d = payload[0].payload;
                  const mol = d.mol as Molecule;
                  return (
                    <div className="bg-white border border-gray-200 rounded-lg p-3 shadow-lg text-xs font-mono">
                      <p className="font-semibold text-gray-900">{mol.name}</p>
                      <p className="text-gray-500 mt-1">
                        {xDef.label}: {d.x.toFixed(2)} | {yDef.label}: {d.y.toFixed(3)}
                      </p>
                      {d.isPareto && <p className="text-blue-600 mt-1 font-medium">Pareto optimal</p>}
                    </div>
                  );
                }}
              />

              {/* Pareto frontier line */}
              {showPareto && paretoLine.length > 1 && paretoLine.map((pt, i) => {
                if (i === 0) return null;
                const prev = paretoLine[i - 1];
                return (
                  <ReferenceLine
                    key={`pl-${i}`}
                    segment={[{ x: prev.x, y: prev.y }, { x: pt.x, y: pt.y }]}
                    stroke="#3b82f6"
                    strokeWidth={2}
                    strokeDasharray="6 3"
                  />
                );
              })}

              <Scatter
                data={sortedData}
                onClick={(_: unknown, idx: number) => {
                  const d = sortedData[idx];
                  setSelected(d?.index ?? null);
                }}
              >
                {sortedData.map((entry, i) => {
                  const isPareto = showPareto && entry.isPareto;
                  const isSelected = selected === entry.index;
                  return (
                    <Cell
                      key={i}
                      fill={getColorForMol(entry.mol, colorBy, maxRank)}
                      stroke={isPareto ? '#1d4ed8' : isSelected ? '#111' : 'none'}
                      strokeWidth={isPareto ? 2 : isSelected ? 2 : 0}
                      r={isPareto ? 7 : isSelected ? 7 : 4}
                    />
                  );
                })}
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
        </div>

        {/* Detail sidebar */}
        {activeMol && (
          <div className="w-72 border border-gray-200 rounded-xl bg-white p-4 shadow-sm flex flex-col gap-3 shrink-0">
            <img src={getMolSvgUrl(activeMol.smiles, 200, 200)} alt="" className="w-full h-40 object-contain" />
            <div className="flex items-center gap-2">
              <p className="font-mono font-semibold text-gray-900 text-sm">{activeMol.name}</p>
              {paretoSet.has(selected!) && (
                <span className="text-xs px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 font-mono">
                  Pareto
                </span>
              )}
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              {[
                { l: 'Rank', v: `${activeMol.rank}` },
                { l: 'Vina', v: `${activeMol.binding_affinity.toFixed(2)}` },
                { l: 'QED', v: activeMol.qed_score.toFixed(3) },
                { l: 'SA', v: activeMol.sa_score.toFixed(1) },
                { l: 'MW', v: `${activeMol.mol_weight.toFixed(0)} Da` },
                { l: 'LogP', v: activeMol.logp.toFixed(2) },
              ].map(({ l, v }) => (
                <div key={l}>
                  <span className="text-gray-400">{l}</span>
                  <p className="font-mono text-gray-700">{v}</p>
                </div>
              ))}
            </div>
            {activeMol.admet_profile && (
              <div className="border-t border-gray-100 pt-2 grid grid-cols-3 gap-1 text-xs font-mono">
                <div>
                  <span className="text-gray-400">hERG</span>
                  <p className={activeMol.admet_profile.herg_inhibitor > 0.5 ? 'text-orange-600' : 'text-blue-600'}>
                    {activeMol.admet_profile.herg_inhibitor.toFixed(2)}
                  </p>
                </div>
                <div>
                  <span className="text-gray-400">AMES</span>
                  <p className={activeMol.admet_profile.ames_mutagenicity > 0.5 ? 'text-orange-600' : 'text-blue-600'}>
                    {activeMol.admet_profile.ames_mutagenicity.toFixed(2)}
                  </p>
                </div>
                <div>
                  <span className="text-gray-400">DILI</span>
                  <p className={activeMol.admet_profile.dili_risk > 0.5 ? 'text-orange-600' : 'text-blue-600'}>
                    {activeMol.admet_profile.dili_risk.toFixed(2)}
                  </p>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="flex items-center gap-4 text-xs text-gray-400 font-mono flex-wrap">
        {showPareto && (
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full border-2 border-blue-700 bg-blue-100" />
            Pareto optimal ({paretoSet.size} of {molecules.length})
          </span>
        )}
        {colorBy === 'safety' && (
          <>
            <span className="text-gray-500 font-medium">Safety:</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-blue-500" />Safe</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" />Caution</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-orange-500" />Danger</span>
          </>
        )}
        {colorBy === 'composite_score' && (
          <>
            <span className="text-gray-500 font-medium">Composite Score:</span>
            <span>Low</span>
            <div
              className="h-2 w-28 rounded-full"
              style={{ background: 'linear-gradient(to right, rgb(249,115,22), rgb(148,163,184), rgb(59,130,246))' }}
            />
            <span>High</span>
          </>
        )}
        {colorBy === 'rank' && (
          <>
            <span className="text-gray-500 font-medium">Rank:</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-green-500" />Best</span>
            <div
              className="h-2 w-28 rounded-full"
              style={{ background: 'linear-gradient(to right, hsl(120,70%,50%), hsl(60,70%,50%), hsl(0,70%,50%))' }}
            />
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" />Worst</span>
          </>
        )}
        {colorBy === 'lipinski' && (
          <>
            <span className="text-gray-500 font-medium">Lipinski:</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />Pass</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500" />Fail</span>
          </>
        )}
      </div>
    </div>
  );
}
