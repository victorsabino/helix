import { useState, useEffect, useMemo } from 'react';
import { ScatterChart, Scatter, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import type { Molecule } from '../../types';
import { getMolSvgUrl } from '../../api/client';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8001';

interface Point {
  x: number;
  y: number;
  smiles: string;
  index: number;
}

type ColorBy = 'binding_affinity' | 'qed_score' | 'composite_score' | 'sa_score' | 'safety';

const COLOR_OPTIONS: { key: ColorBy; label: string }[] = [
  { key: 'composite_score', label: 'Composite Score' },
  { key: 'binding_affinity', label: 'Binding Affinity' },
  { key: 'qed_score', label: 'QED' },
  { key: 'sa_score', label: 'SA Score' },
  { key: 'safety', label: 'Safety' },
];

function getColor(mol: Molecule, colorBy: ColorBy): string {
  if (colorBy === 'safety') {
    const admet = mol.admet_profile;
    if (!admet) return '#94a3b8';
    const danger = (admet.herg_inhibitor ?? 0) > 0.5 || (admet.ames_mutagenicity ?? 0) > 0.5;
    return danger ? '#f97316' : '#3b82f6';
  }

  let val: number;
  let min: number;
  let max: number;
  let invert = false;

  switch (colorBy) {
    case 'binding_affinity':
      val = mol.binding_affinity; min = -12; max = -4; invert = true; break;
    case 'qed_score':
      val = mol.qed_score; min = 0; max = 1; break;
    case 'composite_score':
      val = (mol as any).composite_score ?? 0.5; min = 0; max = 1; break;
    case 'sa_score':
      val = mol.sa_score; min = 1; max = 6; invert = true; break;
    default:
      return '#94a3b8';
  }

  let t = Math.max(0, Math.min(1, (val - min) / (max - min)));
  if (invert) t = 1 - t;

  // t=0 → Orange (bad), t=0.5 → Gray (neutral), t=1 → Blue (good)
  if (t < 0.5) {
    const u = t * 2; // 0→1
    const r = Math.round(249 + (148 - 249) * u);
    const g = Math.round(115 + (163 - 115) * u);
    const b = Math.round(22 + (184 - 22) * u);
    return `rgb(${r},${g},${b})`;
  } else {
    const u = (t - 0.5) * 2; // 0→1
    const r = Math.round(148 + (59 - 148) * u);
    const g = Math.round(163 + (130 - 163) * u);
    const b = Math.round(184 + (246 - 184) * u);
    return `rgb(${r},${g},${b})`;
  }
}

interface Props {
  molecules: Molecule[];
}

export function ChemSpaceTab({ molecules }: Props) {
  const [points, setPoints] = useState<Point[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [colorBy, setColorBy] = useState<ColorBy>('composite_score');
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    if (molecules.length < 3) return;

    const controller = new AbortController();

    async function project() {
      setLoading(true);
      setError(null);
      try {
        const resp = await fetch(`${API_BASE}/api/chemspace/project`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            smiles_list: molecules.map(m => m.smiles),
            perplexity: Math.min(15, Math.floor(molecules.length / 3)),
          }),
          signal: controller.signal,
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        setPoints(data.points);
      } catch (e) {
        if (e instanceof DOMException && e.name === 'AbortError') return;
        setError(e instanceof Error ? e.message : 'Failed');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    project();
    return () => controller.abort();
  }, [molecules]);

  const chartData = useMemo(() =>
    points.map(p => ({
      ...p,
      mol: molecules[p.index],
    })),
    [points, molecules]
  );

  const activeMol = selected != null ? molecules[selected] : hovered != null ? molecules[hovered] : null;

  return (
    <div className="flex flex-col gap-4 py-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-700">Chemical Space</h2>
          <p className="text-xs text-gray-400 mt-0.5">t-SNE projection of Morgan fingerprints. Each dot is a candidate molecule.</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-400">Color by:</span>
          {COLOR_OPTIONS.map(opt => (
            <button
              key={opt.key}
              onClick={() => setColorBy(opt.key)}
              className={`px-2.5 py-1 rounded text-xs font-mono border transition-colors ${
                colorBy === opt.key
                  ? 'bg-gray-100 border-gray-300 text-gray-700'
                  : 'border-gray-200 text-gray-400 hover:text-gray-600'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="border border-gray-200 rounded-xl p-16 flex items-center justify-center bg-white">
          <div className="flex items-center gap-3 text-gray-500">
            <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm">Computing t-SNE projection...</span>
          </div>
        </div>
      )}

      {error && (
        <div className="border border-red-200 bg-red-50 rounded-xl px-4 py-3 text-red-600 text-sm">{error}</div>
      )}

      {!loading && points.length > 0 && (
        <div className="flex gap-4">
          {/* Chart */}
          <div className="flex-1 border border-gray-200 rounded-xl bg-white p-4 shadow-sm">
            <ResponsiveContainer width="100%" height={450}>
              <ScatterChart margin={{ top: 10, right: 10, bottom: 10, left: 10 }}>
                <XAxis type="number" dataKey="x" tick={false} axisLine={false} />
                <YAxis type="number" dataKey="y" tick={false} axisLine={false} />
                <Tooltip
                  content={({ payload }) => {
                    if (!payload?.[0]) return null;
                    const d = payload[0].payload;
                    const mol = d.mol as Molecule;
                    return (
                      <div className="bg-white border border-gray-200 rounded-lg p-3 shadow-lg text-xs">
                        <p className="font-mono font-semibold text-gray-900">{mol.name}</p>
                        <p className="text-gray-500 mt-1">Vina: {mol.binding_affinity.toFixed(2)} | QED: {mol.qed_score.toFixed(3)}</p>
                      </div>
                    );
                  }}
                />
                <Scatter
                  data={chartData}
                  onClick={(_: unknown, idx: number) => { const d = chartData[idx]; setSelected(d?.index ?? null); }}
                  onMouseEnter={(_: unknown, idx: number) => { const d = chartData[idx]; setHovered(d?.index ?? null); }}
                  onMouseLeave={() => setHovered(null)}
                >
                  {chartData.map((entry, i) => (
                    <Cell
                      key={i}
                      fill={entry.mol ? getColor(entry.mol, colorBy) : '#94a3b8'}
                      stroke={selected === entry.index ? '#111' : 'none'}
                      strokeWidth={selected === entry.index ? 2 : 0}
                      r={selected === entry.index ? 8 : hovered === entry.index ? 7 : 5}
                    />
                  ))}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>

            {/* Color scale legend */}
            <div className="mt-3 flex items-center gap-3 text-xs font-mono text-gray-400">
              {colorBy === 'safety' ? (
                <>
                  <span className="text-gray-500 font-medium">Safety:</span>
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" />Safe</span>
                  <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full bg-red-500 inline-block" />Danger</span>
                </>
              ) : (
                <>
                  <span className="text-gray-500 font-medium">
                    {COLOR_OPTIONS.find(o => o.key === colorBy)?.label}:
                  </span>
                  <span className="text-gray-400">Low</span>
                  <div
                    className="h-2 w-32 rounded-full"
                    style={{ background: 'linear-gradient(to right, rgb(249,115,22), rgb(148,163,184), rgb(59,130,246))' }}
                  />
                  <span className="text-gray-400">High</span>
                </>
              )}
            </div>
          </div>

          {/* Detail sidebar */}
          {activeMol && (
            <div className="w-64 border border-gray-200 rounded-xl bg-white p-4 shadow-sm flex flex-col gap-3 shrink-0">
              <img src={getMolSvgUrl(activeMol.smiles, 200, 200)} alt="" className="w-full h-40 object-contain" />
              <p className="font-mono font-semibold text-gray-900 text-sm">{activeMol.name}</p>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {[
                  { l: 'Rank', v: activeMol.rank },
                  { l: 'Vina', v: `${activeMol.binding_affinity.toFixed(2)}` },
                  { l: 'QED', v: activeMol.qed_score.toFixed(3) },
                  { l: 'SA', v: activeMol.sa_score.toFixed(1) },
                  { l: 'MW', v: `${activeMol.mol_weight.toFixed(0)}` },
                  { l: 'LogP', v: activeMol.logp.toFixed(2) },
                ].map(({ l, v }) => (
                  <div key={l}>
                    <span className="text-gray-400">{l}</span>
                    <p className="font-mono text-gray-700">{v}</p>
                  </div>
                ))}
              </div>
              {activeMol.admet_profile && (
                <div className="border-t border-gray-100 pt-2">
                  <p className="text-xs text-gray-400 mb-1">Safety</p>
                  <div className="flex gap-2 text-xs font-mono">
                    <span className={activeMol.admet_profile.herg_inhibitor > 0.5 ? 'text-orange-600' : 'text-blue-600'}>
                      hERG {activeMol.admet_profile.herg_inhibitor.toFixed(2)}
                    </span>
                    <span className={activeMol.admet_profile.ames_mutagenicity > 0.5 ? 'text-orange-600' : 'text-blue-600'}>
                      AMES {activeMol.admet_profile.ames_mutagenicity.toFixed(2)}
                    </span>
                  </div>
                </div>
              )}
              <p className="text-xs text-gray-400 font-mono break-all">{activeMol.smiles.length > 80 ? activeMol.smiles.slice(0, 80) + '...' : activeMol.smiles}</p>
            </div>
          )}
        </div>
      )}

      {!loading && molecules.length < 3 && (
        <div className="border border-gray-200 rounded-xl p-12 text-center text-gray-400 text-sm bg-white">
          Need at least 3 molecules for chemical space projection.
        </div>
      )}
    </div>
  );
}
