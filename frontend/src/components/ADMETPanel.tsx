import type { ADMETProfile } from '../types';

interface Props {
  admet: ADMETProfile;
  moleculeName: string;
}

function Metric({
  label,
  value,
  unit,
  good,
  warn,
  bad,
  displayValue,
}: {
  label: string;
  value: number;
  unit?: string;
  good?: (v: number) => boolean;
  warn?: (v: number) => boolean;
  bad?: (v: number) => boolean;
  displayValue?: string;
}) {
  const color =
    bad && bad(value)
      ? 'text-red-400'
      : warn && warn(value)
      ? 'text-amber-400'
      : good && good(value)
      ? 'text-emerald-400'
      : 'text-gray-300';

  const display = displayValue ?? `${value.toFixed(2)}${unit ? ' ' + unit : ''}`;

  return (
    <div className="flex items-center justify-between py-1 border-b border-gray-800/50 last:border-0">
      <span className="text-xs text-gray-500 font-mono">{label}</span>
      <span className={`text-xs font-mono tabular-nums ${color}`}>{display}</span>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-gray-900/60 rounded-lg border border-gray-800 p-3">
      <h4 className="text-xs font-mono text-gray-500 uppercase tracking-widest mb-2">{title}</h4>
      {children}
    </div>
  );
}

export function ADMETPanel({ admet, moleculeName }: Props) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
      <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest mb-4">
        ADMET Profile — <span className="text-white normal-case font-medium">{moleculeName}</span>
      </h3>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <Section title="Absorption">
          <Metric
            label="Bioavailability"
            value={admet.bioavailability}
            good={(v) => v > 0.7}
            warn={(v) => v >= 0.4 && v <= 0.7}
            bad={(v) => v < 0.4}
          />
          <Metric
            label="Caco-2 perm."
            value={admet.caco2_permeability}
            displayValue={admet.caco2_permeability.toFixed(2)}
            good={(v) => v > -5.5}
            bad={(v) => v < -7}
          />
          <Metric
            label="HIA"
            value={admet.hia}
            good={(v) => v > 0.7}
            warn={(v) => v >= 0.4 && v <= 0.7}
            bad={(v) => v < 0.4}
          />
          <Metric
            label="P-gp substrate"
            value={admet.pgp_substrate}
            warn={(v) => v > 0.5}
          />
        </Section>

        <Section title="Distribution">
          <Metric
            label="BBB penetration"
            value={admet.bbb_penetration}
          />
          <Metric
            label="PPBR"
            value={admet.ppbr}
            unit="%"
            displayValue={`${admet.ppbr.toFixed(1)}%`}
          />
          <Metric
            label="VDss"
            value={admet.vdss}
            displayValue={admet.vdss.toFixed(2)}
          />
        </Section>

        <Section title="Metabolism">
          <Metric
            label="CYP2D6 inh."
            value={admet.cyp2d6_inhibitor}
            warn={(v) => v > 0.5}
            bad={(v) => v > 0.7}
          />
          <Metric
            label="CYP3A4 inh."
            value={admet.cyp3a4_inhibitor}
            warn={(v) => v > 0.5}
            bad={(v) => v > 0.7}
          />
          <Metric
            label="CYP2C9 inh."
            value={admet.cyp2c9_inhibitor}
            warn={(v) => v > 0.5}
            bad={(v) => v > 0.7}
          />
        </Section>

        <Section title="Excretion">
          <Metric
            label="Clearance (hepatocyte)"
            value={admet.clearance_hepatocyte}
            displayValue={admet.clearance_hepatocyte.toFixed(2)}
          />
          <Metric
            label="Half-life"
            value={admet.half_life}
            unit="h"
            displayValue={`${admet.half_life.toFixed(1)} h`}
          />
        </Section>

        <Section title="Toxicity">
          <Metric
            label="hERG"
            value={admet.herg_inhibitor}
            good={(v) => v < 0.3}
            warn={(v) => v >= 0.3 && v <= 0.5}
            bad={(v) => v > 0.5}
            displayValue={`${admet.herg_inhibitor > 0.5 ? '⚠ ' : admet.herg_inhibitor < 0.3 ? '✓ ' : ''}${admet.herg_inhibitor.toFixed(2)}`}
          />
          <Metric
            label="AMES mutagenicity"
            value={admet.ames_mutagenicity}
            good={(v) => v < 0.3}
            warn={(v) => v >= 0.3 && v <= 0.5}
            bad={(v) => v > 0.5}
            displayValue={`${admet.ames_mutagenicity < 0.3 ? '✓ ' : admet.ames_mutagenicity > 0.5 ? '⚠ ' : ''}${admet.ames_mutagenicity.toFixed(2)}`}
          />
          <Metric
            label="DILI risk"
            value={admet.dili_risk}
            good={(v) => v < 0.3}
            warn={(v) => v >= 0.3 && v <= 0.7}
            bad={(v) => v > 0.7}
            displayValue={`${admet.dili_risk > 0.7 ? '⚠ ' : ''}${admet.dili_risk.toFixed(2)}`}
          />
          <Metric
            label="LD50"
            value={admet.ld50}
            displayValue={admet.ld50.toFixed(2)}
          />
          <Metric
            label="Clinical toxicity"
            value={admet.clinical_toxicity}
            warn={(v) => v > 0.5}
            bad={(v) => v > 0.7}
          />
          <Metric
            label="Carcinogenicity"
            value={admet.carcinogenicity}
            warn={(v) => v > 0.3}
            bad={(v) => v > 0.5}
          />
          <Metric
            label="Skin reaction"
            value={admet.skin_reaction}
            warn={(v) => v > 0.3}
            bad={(v) => v > 0.5}
          />
        </Section>

        <Section title="Physicochemical">
          <Metric
            label="Solubility"
            value={admet.solubility}
            displayValue={admet.solubility.toFixed(2)}
          />
          <Metric
            label="Lipophilicity"
            value={admet.lipophilicity}
            displayValue={admet.lipophilicity.toFixed(2)}
          />
        </Section>
      </div>
    </div>
  );
}
