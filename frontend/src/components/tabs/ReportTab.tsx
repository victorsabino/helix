import type { Molecule, VariantAnalysis } from '../../types';
import { Badge } from '../ui/Badge';

interface Props {
  molecules: Molecule[];
  variantData: VariantAnalysis | null;
  jobId: string;
}

function ScoreDots({ value, max = 5 }: { value: number; max?: number }) {
  return (
    <span className="flex gap-0.5 items-center">
      {Array.from({ length: max }).map((_, i) => (
        <span
          key={i}
          className={`inline-block w-2.5 h-2.5 rounded-full ${i < value ? 'bg-gray-800' : 'bg-gray-200'}`}
          style={{ backgroundColor: i < value ? '#1f2937' : '#d1d5db' }}
        />
      ))}
    </span>
  );
}

function getBindingDots(affinity: number) {
  return Math.max(1, Math.min(5, Math.round((-affinity - 4) / 1.6)));
}

function getDruglikeness(mol: Molecule) {
  if (mol.qed_score > 0.8) return { dots: 5, label: 'Excellent' };
  if (mol.qed_score > 0.6) return { dots: 4, label: 'Good' };
  if (mol.qed_score > 0.4) return { dots: 3, label: 'Moderate' };
  return { dots: 2, label: 'Low' };
}

function getSafetyProfile(mol: Molecule): { dots: number; label: string; concern: string | null } {
  const admet = mol.admet_profile;
  if (!admet) return { dots: 3, label: 'Unknown', concern: null };
  if (admet.herg_inhibitor > 0.5) return { dots: 2, label: 'Moderate risk', concern: 'hERG inhibition (cardiac risk)' };
  if (admet.ames_mutagenicity > 0.5) return { dots: 2, label: 'Moderate risk', concern: 'AMES mutagenicity' };
  if (admet.dili_risk > 0.7) return { dots: 2, label: 'Moderate risk', concern: 'DILI risk' };
  if (admet.herg_inhibitor > 0.3) return { dots: 3, label: 'Moderate', concern: 'Mild hERG concern' };
  return { dots: 5, label: 'Favorable', concern: null };
}

export function ReportTab({ molecules, variantData, jobId }: Props) {
  const top = [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 5);
  const today = new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
  const impact = variantData?.mutation_impact;

  const handlePrint = () => window.print();
  const handleExportPDF = () => window.print();

  return (
    <div className="py-6">
      {/* Action buttons — hidden on print */}
      <div className="flex justify-end gap-3 mb-6 print:hidden">
        <button
          onClick={handleExportPDF}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border border-gray-200 text-gray-700 hover:text-gray-900 hover:border-gray-300 transition-colors"
        >
          Export PDF
        </button>
        <button
          onClick={handlePrint}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-gray-900 hover:bg-gray-800 text-white transition-colors"
        >
          Print
        </button>
      </div>

      {/* Report body */}
      <div className="border border-gray-200 rounded-xl p-8 font-sans max-w-3xl mx-auto bg-white print:bg-white print:text-black print:border-gray-300">
        {/* Header */}
        <div className="border-b border-gray-200 pb-6 mb-6">
          <p className="text-xs font-mono text-gray-500 uppercase tracking-widest mb-2">Therapeutic Candidate Report</p>
          {variantData ? (
            <h1 className="text-2xl font-semibold text-gray-900">
              {variantData.gene} · {variantData.variant}
            </h1>
          ) : (
            <h1 className="text-2xl font-semibold text-gray-900">Analysis Report</h1>
          )}
          <p className="text-sm text-gray-500 mt-1 font-mono">Generated: {today}</p>
          {variantData?.clinical_significance && (
            <div className="mt-3">
              <Badge variant={variantData.clinical_significance.toLowerCase().includes('pathogenic') ? 'pathogenic' : 'neutral'}>
                {variantData.clinical_significance}
              </Badge>
            </div>
          )}
        </div>

        {/* Clinical Significance */}
        {variantData && (
          <section className="mb-8">
            <h2 className="text-xs font-mono uppercase tracking-widest text-gray-500 mb-3">Clinical Significance</h2>
            <p className="text-sm text-gray-700 leading-relaxed">
              {variantData.clinical_significance
                ? `This variant is classified as ${variantData.clinical_significance} by ClinVar.`
                : `Variant ${variantData.variant} in gene ${variantData.gene}.`}
              {impact
                ? ` The mutation ${impact.wt_residue}→${impact.mutant_residue} at position ${impact.position} is classified as ${impact.severity}.`
                : ''}
              {variantData.uniprot_id
                ? ` UniProt accession: ${variantData.uniprot_id}.`
                : ''}
            </p>
          </section>
        )}

        {/* Therapeutic Candidates */}
        <section className="mb-8">
          <h2 className="text-xs font-mono uppercase tracking-widest text-gray-500 mb-3">Therapeutic Candidates</h2>
          <p className="text-sm text-gray-700 mb-4">
            We identified {molecules.length} candidate molecules through AI-guided molecular design.{' '}
            The top candidates are ranked by binding affinity to the target protein pocket.
          </p>

          <div className="flex flex-col gap-4">
            {top.map((mol, i) => {
              const dl = getDruglikeness(mol);
              const sp = getSafetyProfile(mol);
              const bindingDots = getBindingDots(mol.binding_affinity);
              return (
                <div key={mol.id || mol.smiles} className="border border-gray-200 rounded-xl p-5">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="font-mono font-medium text-gray-900">
                      Candidate {i + 1}: {mol.name}
                    </h3>
                    <span className="text-xs font-mono text-gray-500">Vina: {mol.binding_affinity.toFixed(2)} kcal/mol</span>
                  </div>
                  <div className="flex flex-col gap-2 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 font-mono">Binding strength</span>
                      <div className="flex items-center gap-2">
                        <ScoreDots value={bindingDots} />
                        <span className="text-xs font-mono text-gray-500">
                          {bindingDots >= 4 ? 'Strong' : bindingDots >= 3 ? 'Moderate' : 'Weak'}
                        </span>
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 font-mono">Drug-likeness</span>
                      <div className="flex items-center gap-2">
                        <ScoreDots value={dl.dots} />
                        <span className="text-xs font-mono text-gray-500">{dl.label}</span>
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 font-mono">Safety profile</span>
                      <div className="flex items-center gap-2">
                        <ScoreDots value={sp.dots} />
                        <span className="text-xs font-mono text-gray-500">{sp.label}</span>
                      </div>
                    </div>
                    {sp.concern && (
                      <p className="text-xs text-amber-600 font-mono mt-1">
                        Key concern: {sp.concern}
                      </p>
                    )}
                    <p className="text-xs text-gray-500 font-mono mt-1">
                      Recommendation: {sp.dots >= 4 ? 'Proceed to in vitro validation' : 'Proceed with structural optimization'}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Methodology */}
        <section>
          <h2 className="text-xs font-mono uppercase tracking-widest text-gray-500 mb-3">Methodology</h2>
          <div className="text-sm text-gray-500 font-mono flex flex-col gap-1">
            <p>Molecules generated by REINVENT4 (AstraZeneca)</p>
            <p>Docking: AutoDock Vina 1.2.7</p>
            <p>Safety: ADMET-AI (21 properties)</p>
            <p>Job ID: {jobId}</p>
          </div>
        </section>
      </div>
    </div>
  );
}
