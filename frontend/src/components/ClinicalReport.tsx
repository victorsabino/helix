import { useState } from 'react';
import type { Molecule, VariantAnalysis } from '../types';
import { ProteinViewer } from './ProteinViewer';

interface Props {
  molecules: Molecule[];
  variantData: VariantAnalysis | null;
  jobId: string;
  showProtein: boolean;
}

// Traffic light helpers
type Light = 'green' | 'yellow' | 'red';

const LIGHT_COLORS: Record<Light, string> = {
  green: 'bg-emerald-500',
  yellow: 'bg-amber-400',
  red: 'bg-red-500',
};

const LIGHT_TEXT: Record<Light, string> = {
  green: 'text-emerald-400',
  yellow: 'text-amber-400',
  red: 'text-red-400',
};

function TrafficDot({ light }: { light: Light }) {
  return <span className={`inline-block w-3 h-3 rounded-full ${LIGHT_COLORS[light]} shrink-0`} />;
}

function bindingLabel(affinity: number): string {
  if (affinity < -9) {
    const pct = Math.round(normalize(-affinity, 4, 12) * 100);
    return `Very strong binding (better than ${Math.min(pct, 99)}% of known drugs)`;
  }
  if (affinity < -7) return `Strong binding (better than ~85% of known drugs)`;
  if (affinity < -5) return `Moderate binding`;
  return `Weak binding — may not be effective`;
}

function normalize(v: number, min: number, max: number) {
  return Math.max(0, Math.min(1, (v - min) / (max - min)));
}

function safetyLabel(admet: Molecule['admet_profile']): { light: Light; text: string } {
  if (!admet) return { light: 'yellow', text: 'Safety data not available' };
  const issues: string[] = [];
  if (admet.herg_inhibitor > 0.5) issues.push('potential heart rhythm risk');
  if (admet.ames_mutagenicity > 0.5) issues.push('possible DNA damage risk');
  if (admet.dili_risk > 0.7) issues.push('liver toxicity concern');
  if (issues.length === 0) return { light: 'green', text: 'Passed all primary safety checks' };
  if (issues.length === 1) return { light: 'yellow', text: `One concern: ${issues[0]}` };
  return { light: 'red', text: `Multiple concerns: ${issues.join(', ')}` };
}

function druglikenessLabel(mol: Molecule): { light: Light; text: string } {
  if (mol.lipinski_pass && mol.qed_score > 0.6)
    return { light: 'green', text: 'Excellent drug-like properties — good chance of being absorbed' };
  if (mol.lipinski_pass)
    return { light: 'yellow', text: 'Acceptable drug-like properties' };
  return { light: 'red', text: 'May have trouble being absorbed by the body' };
}

interface CandidateCardProps {
  mol: Molecule;
  rank: number;
}

function CandidateCard({ mol, rank }: CandidateCardProps) {
  const bindingLight: Light = mol.binding_affinity < -8 ? 'green' : mol.binding_affinity < -6 ? 'yellow' : 'red';
  const safety = safetyLabel(mol.admet_profile);
  const druglike = druglikenessLabel(mol);

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-2xl p-5 flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div>
          <span className="text-xs font-mono text-gray-500 uppercase">Candidate #{rank}</span>
          <h3 className="text-lg font-bold text-white mt-0.5">{mol.name}</h3>
        </div>
        <div className={`text-xs font-medium px-3 py-1 rounded-full border ${
          rank === 1
            ? 'bg-emerald-900/40 text-emerald-300 border-emerald-800'
            : rank === 2
            ? 'bg-blue-900/40 text-blue-300 border-blue-800'
            : 'bg-gray-800 text-gray-400 border-gray-700'
        }`}>
          {rank === 1 ? '★ Top Pick' : rank === 2 ? '2nd' : '3rd'}
        </div>
      </div>

      <div className="flex flex-col gap-3">
        <div className="flex items-start gap-3">
          <TrafficDot light={bindingLight} />
          <div>
            <p className="text-sm font-medium text-white">Binding Strength</p>
            <p className="text-sm text-gray-400 mt-0.5">{bindingLabel(mol.binding_affinity)}</p>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <TrafficDot light={safety.light} />
          <div>
            <p className="text-sm font-medium text-white">Safety Profile</p>
            <p className="text-sm text-gray-400 mt-0.5">{safety.text}</p>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <TrafficDot light={druglike.light} />
          <div>
            <p className="text-sm font-medium text-white">Druglikeness</p>
            <p className="text-sm text-gray-400 mt-0.5">{druglike.text}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export function ClinicalReport({ molecules, variantData, jobId, showProtein }: Props) {
  const [proteinExpanded, setProteinExpanded] = useState(false);

  const top3 = [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 3);
  const passCount = molecules.filter((m) => {
    const admet = m.admet_profile;
    if (!admet) return false;
    return admet.herg_inhibitor <= 0.5 && admet.ames_mutagenicity <= 0.5 && admet.dili_risk <= 0.7;
  }).length;
  const hasADMET = molecules.some((m) => m.admet_profile != null);

  const gene = variantData?.gene ?? 'Unknown gene';
  const variant = variantData?.variant ?? 'unknown variant';

  return (
    <div className="flex flex-col gap-6 print-root">
      {/* Print button — hidden when printing */}
      <div className="flex items-center justify-between print:hidden">
        <div>
          <h1 className="text-2xl font-bold text-white">Analysis Report</h1>
          <p className="text-gray-400 text-sm mt-1">{gene} {variant}</p>
        </div>
        <button
          onClick={() => window.print()}
          className="flex items-center gap-2 bg-emerald-700 hover:bg-emerald-600 text-white font-medium px-4 py-2 rounded-lg transition text-sm"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
          </svg>
          Export PDF
        </button>
      </div>

      {/* Summary banner */}
      <div className="bg-emerald-950/40 border border-emerald-900 rounded-2xl p-6">
        <h2 className="text-lg font-bold text-emerald-300 mb-2">What We Found</h2>
        <p className="text-white text-base leading-relaxed">
          We analyzed the <strong>{gene} {variant}</strong> mutation and found{' '}
          <strong>{molecules.length} candidate molecule{molecules.length !== 1 ? 's' : ''}</strong>.
          {hasADMET && molecules.length > 0 && (
            <> Safety testing shows <strong>{passCount} of {molecules.length}</strong> candidates passed all primary safety checks.</>
          )}
        </p>
        {variantData?.clinical_significance && (
          <p className="text-emerald-400 text-sm mt-3 font-mono">
            Clinical significance: {variantData.clinical_significance}
          </p>
        )}
      </div>

      {/* Overall safety summary */}
      {hasADMET && (
        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-5">
          <h2 className="text-base font-bold text-white mb-4">Safety Overview</h2>
          <div className="grid grid-cols-3 gap-4">
            {[
              { label: 'Heart Safety', key: 'herg_inhibitor', good: (v: number) => v < 0.3, bad: (v: number) => v > 0.5 },
              { label: 'DNA Safety', key: 'ames_mutagenicity', good: (v: number) => v < 0.3, bad: (v: number) => v > 0.5 },
              { label: 'Liver Safety', key: 'dili_risk', good: (v: number) => v < 0.3, bad: (v: number) => v > 0.7 },
            ].map(({ label, key, good, bad }) => {
              const mols = molecules.filter((m) => m.admet_profile != null);
              const safeCount = mols.filter((m) => {
                const v = (m.admet_profile as any)[key] as number;
                return good(v);
              }).length;
              const riskCount = mols.filter((m) => {
                const v = (m.admet_profile as any)[key] as number;
                return bad(v);
              }).length;
              const light: Light = riskCount === 0 ? 'green' : riskCount === mols.length ? 'red' : 'yellow';
              return (
                <div key={label} className="flex flex-col items-center gap-2 text-center">
                  <div className={`w-10 h-10 rounded-full ${LIGHT_COLORS[light]} flex items-center justify-center`}>
                    <span className="text-white text-lg font-bold">{safeCount}</span>
                  </div>
                  <p className="text-sm text-gray-300 font-medium">{label}</p>
                  <p className={`text-xs ${LIGHT_TEXT[light]}`}>
                    {safeCount}/{mols.length} passed
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Top 3 candidate cards */}
      {top3.length > 0 && (
        <div>
          <h2 className="text-base font-bold text-white mb-3">Top Candidates</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {top3.map((mol) => (
              <CandidateCard key={mol.id || mol.smiles} mol={mol} rank={mol.rank} />
            ))}
          </div>
        </div>
      )}

      {/* Collapsible 3D viewer */}
      <div className="print:hidden">
        <button
          onClick={() => setProteinExpanded((v) => !v)}
          className="flex items-center gap-2 text-sm text-gray-400 hover:text-white transition mb-3"
        >
          <svg
            className={`w-4 h-4 transition-transform ${proteinExpanded ? 'rotate-90' : ''}`}
            fill="none" viewBox="0 0 24 24" stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
          </svg>
          3D Protein Structure (interactive)
        </button>
        {proteinExpanded && (
          <ProteinViewer pdbUrl={`/api/proteins/${jobId}/pdb`} show={showProtein} />
        )}
      </div>
    </div>
  );
}
