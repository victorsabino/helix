import { useMemo } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import type { Molecule } from '../../types';

interface Props {
  molecules: Molecule[];
}

// Heuristic: extract the first ring-like token from SMILES
// Looks for c1, C1, ring closures as a proxy for scaffold identity
function extractScaffoldKey(smiles: string): string {
  // Find first ring system hint: aromatic ring or saturated ring
  const aromatic = smiles.match(/c1[a-z0-9()@#=\-+\[\]]*c/i);
  if (aromatic) return 'Aromatic';

  const aliphatic = smiles.match(/C1[A-Z0-9()@#=\-+\[\]]*C/);
  if (aliphatic) return 'Aliphatic ring';

  // Common patterns
  if (smiles.includes('n1') || smiles.includes('N1')) return 'N-heterocycle';
  if (smiles.includes('o1') || smiles.includes('O1')) return 'O-heterocycle';
  if (smiles.includes('s1') || smiles.includes('S1')) return 'S-heterocycle';

  return 'Acyclic';
}

export function ScaffoldAnalysis({ molecules }: Props) {
  const { scaffoldCounts, diversityScore, uniqueSmiles } = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const mol of molecules) {
      const key = extractScaffoldKey(mol.smiles);
      counts[key] = (counts[key] ?? 0) + 1;
    }
    const unique = new Set(molecules.map((m) => m.smiles)).size;
    const diversity = molecules.length > 0 ? unique / molecules.length : 0;
    const sorted = Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([name, count]) => ({ name, count, pct: ((count / molecules.length) * 100).toFixed(0) }));
    return { scaffoldCounts: sorted, diversityScore: diversity, uniqueSmiles: unique };
  }, [molecules]);

  if (molecules.length === 0) return null;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-5">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-gray-900">Scaffold Analysis</h2>
          <p className="text-xs text-gray-500 mt-0.5">Ring system distribution across candidates</p>
        </div>
        <div className="flex gap-4 text-right">
          <div>
            <p className="text-xl font-semibold text-emerald-600">{(diversityScore * 100).toFixed(0)}%</p>
            <p className="text-xs text-gray-500">Diversity</p>
          </div>
          <div>
            <p className="text-xl font-semibold text-gray-900">{uniqueSmiles}</p>
            <p className="text-xs text-gray-500">Unique SMILES</p>
          </div>
        </div>
      </div>

      <ResponsiveContainer width="100%" height={180}>
        <BarChart
          data={scaffoldCounts}
          layout="vertical"
          margin={{ top: 0, right: 40, bottom: 0, left: 80 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fontSize: 10, fill: '#9ca3af' }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            type="category"
            dataKey="name"
            tick={{ fontSize: 11, fill: '#6b7280' }}
            tickLine={false}
            axisLine={false}
            width={76}
          />
          <Tooltip
            contentStyle={{
              fontSize: 11,
              background: 'white',
              border: '1px solid #e5e7eb',
              borderRadius: 8,
            }}
            formatter={(v) => [v, 'Molecules']}
          />
          <Bar dataKey="count" fill="#10b981" radius={[0, 4, 4, 0]} label={{ position: 'right', fontSize: 10, fill: '#9ca3af' }} />
        </BarChart>
      </ResponsiveContainer>

      <div className="mt-3 pt-3 border-t border-gray-100 text-xs text-gray-500">
        Ring classification based on SMILES pattern heuristics. Diversity = unique SMILES / total candidates.
      </div>
    </div>
  );
}
