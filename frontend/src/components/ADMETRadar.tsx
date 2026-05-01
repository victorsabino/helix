import {
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import type { ADMETProfile } from '../types';

interface Props {
  admet: ADMETProfile | null | undefined;
  name?: string;
  compact?: boolean;
}

interface AxisDef {
  key: string;
  label: string;
  /** Compute normalized 0-100 score where higher = better/safer */
  normalize: (a: ADMETProfile) => number;
  /** Raw value for tooltip */
  raw: (a: ADMETProfile) => number;
  /** Tooltip label explaining direction */
  tip: string;
  /** Is this a critical safety axis? Used for worst-axis scoring */
  critical?: boolean;
}

/**
 * 7 axes — optimized for readability (research says 5-8 axes is ideal).
 * Removed redundancies (HIA ≈ Bioavailability), added clearance.
 * All normalized so higher = better/safer.
 */
const AXES: AxisDef[] = [
  {
    key: 'bioavail', label: 'Bioavail.',
    normalize: (a) => a.bioavailability * 100,
    raw: (a) => a.bioavailability,
    tip: 'Oral bioavailability probability',
  },
  {
    key: 'herg', label: 'hERG Safe',
    normalize: (a) => (1 - a.herg_inhibitor) * 100,
    raw: (a) => a.herg_inhibitor,
    tip: 'hERG inhibition prob (lower = safer)',
    critical: true,
  },
  {
    key: 'ames', label: 'AMES Safe',
    normalize: (a) => (1 - a.ames_mutagenicity) * 100,
    raw: (a) => a.ames_mutagenicity,
    tip: 'Mutagenicity prob (lower = safer)',
    critical: true,
  },
  {
    key: 'dili', label: 'DILI Safe',
    normalize: (a) => (1 - a.dili_risk) * 100,
    raw: (a) => a.dili_risk,
    tip: 'Liver injury prob (lower = safer)',
    critical: true,
  },
  {
    key: 'clearance', label: 'Stability',
    // Hepatocyte clearance: lower = more stable. Typical range 0-100 µL/min/10⁶ cells.
    // <30 = high stability, >70 = low stability
    normalize: (a) => Math.max(0, Math.min(100, (1 - a.clearance_hepatocyte / 100) * 100)),
    raw: (a) => a.clearance_hepatocyte,
    tip: 'Metabolic stability (lower clearance = better)',
  },
  {
    key: 'solubility', label: 'Solubility',
    // LogS typically -6 (insoluble) to -1 (very soluble) for drug-like molecules
    normalize: (a) => Math.max(0, Math.min(100, ((a.solubility + 6) / 5) * 100)),
    raw: (a) => a.solubility,
    tip: 'Aqueous solubility (logS, higher = more soluble)',
  },
  {
    key: 'cyp3a4', label: 'CYP3A4 Safe',
    normalize: (a) => (1 - a.cyp3a4_inhibitor) * 100,
    raw: (a) => a.cyp3a4_inhibitor,
    tip: 'CYP3A4 inhibition prob (lower = safer)',
  },
];

/**
 * ADMET Radar Chart — 7-axis spider plot for at-a-glance safety profiling.
 *
 * Scoring: uses worst-axis approach for critical tox flags (hERG, AMES, DILI).
 * If ANY critical axis is below 50, the molecule is flagged as "Concerning"
 * regardless of overall average. This prevents a potent hERG blocker from
 * appearing green due to high scores elsewhere.
 */
export function ADMETRadar({ admet, name = 'Molecule', compact = false }: Props) {
  if (!admet) {
    return (
      <div className="bg-white border border-gray-200 rounded-xl flex items-center justify-center h-48">
        <p className="text-gray-400 text-sm font-mono">No ADMET data</p>
      </div>
    );
  }

  const data = AXES.map((ax) => ({
    axis: ax.label,
    value: Math.round(ax.normalize(admet)),
    raw: ax.raw(admet),
    tip: ax.tip,
    critical: ax.critical,
  }));

  // Worst-axis scoring: critical tox flags can override the overall assessment
  const criticalAxes = data.filter((d) => d.critical);
  const worstCritical = criticalAxes.length > 0 ? Math.min(...criticalAxes.map((d) => d.value)) : 100;
  const avg = Math.round(data.reduce((s, d) => s + d.value, 0) / data.length);

  // If any critical axis is below 50, force "Concerning" regardless of average
  let fillColor: string;
  let safetyLabel: string;
  if (worstCritical < 50) {
    fillColor = '#ef4444';
    safetyLabel = 'Concerning';
  } else if (avg >= 65) {
    fillColor = '#10b981';
    safetyLabel = 'Favorable';
  } else if (avg >= 45) {
    fillColor = '#f59e0b';
    safetyLabel = 'Moderate';
  } else {
    fillColor = '#ef4444';
    safetyLabel = 'Concerning';
  }

  const height = compact ? 220 : 300;

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4">
      {!compact && (
        <div className="flex items-center justify-between px-1 pb-2">
          <div>
            <h3 className="text-xs font-mono text-gray-500 uppercase tracking-widest">ADMET Safety</h3>
            {name && <p className="text-sm text-gray-900 mt-0.5 font-medium">{name}</p>}
          </div>
          <div className="flex items-center gap-2">
            <div className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: fillColor }} />
            <span className="text-xs font-mono" style={{ color: fillColor }}>
              {safetyLabel} ({avg}/100)
            </span>
          </div>
        </div>
      )}
      <ResponsiveContainer width="100%" height={height}>
        <RadarChart data={data} cx="50%" cy="50%" outerRadius={compact ? '65%' : '70%'}>
          <PolarGrid stroke="#e5e7eb" />
          <PolarAngleAxis
            dataKey="axis"
            tick={{ fill: '#6b7280', fontSize: compact ? 10 : 11, fontFamily: 'monospace' }}
          />
          <Radar
            name="ADMET"
            dataKey="value"
            stroke={fillColor}
            fill={fillColor}
            fillOpacity={0.2}
            strokeWidth={2}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#fff',
              border: '1px solid #e5e7eb',
              borderRadius: 8,
              fontSize: 11,
              fontFamily: 'monospace',
              maxWidth: 220,
            }}
            formatter={(_v: number, _name: string, entry: { payload?: { value: number; raw: number; tip: string; axis: string } }) => {
              const d = entry?.payload;
              if (!d) return ['', ''];
              return [`${d.value}/100 (${d.tip}: ${d.raw.toFixed(3)})`, d.axis];
            }}
          />
        </RadarChart>
      </ResponsiveContainer>
      {compact && (
        <div className="flex items-center justify-center gap-2 -mt-1">
          <div className="w-2 h-2 rounded-full" style={{ backgroundColor: fillColor }} />
          <span className="text-xs font-mono" style={{ color: fillColor }}>
            {safetyLabel} ({avg})
          </span>
        </div>
      )}
    </div>
  );
}
