import type { Molecule, VariantAnalysis } from '../../types';
import { MetricCard } from '../ui/MetricCard';
import { Badge } from '../ui/Badge';
import { VariantSummary } from '../VariantSummary';
import { PropertyDistributions } from '../research/PropertyDistributions';
import { ChemicalSpacePlot } from '../research/ChemicalSpacePlot';
import { CandidateComparison } from '../research/CandidateComparison';
import { MoleculeView } from '../research/MoleculeView';
import { ADMETRadar } from '../ADMETRadar';

interface Props {
  molecules: Molecule[];
  variantData: VariantAnalysis | null;
  onSelectTab: (tab: string) => void;
}

function ScoreDots({ value, max = 5 }: { value: number; max?: number }) {
  const filled = Math.round(value);
  return (
    <span className="flex gap-0.5">
      {Array.from({ length: max }).map((_, i) => (
        <span
          key={i}
          className={`inline-block w-2 h-2 rounded-full ${i < filled ? 'bg-emerald-500' : 'bg-gray-700'}`}
        />
      ))}
    </span>
  );
}

function normalizeBinding(v: number) {
  // -12 → 5 dots, -4 → 1 dot
  return Math.max(1, Math.min(5, Math.round((-v - 4) / 1.6)));
}

function normalizeSafety(mol: Molecule) {
  if (!mol.admet_profile) return 3;
  const herg = mol.admet_profile.herg_inhibitor;
  const ames = mol.admet_profile.ames_mutagenicity;
  if (herg < 0.3 && ames < 0.3) return 5;
  if (herg < 0.5 && ames < 0.5) return 3;
  return 2;
}

export function OverviewTab({ molecules, variantData, onSelectTab }: Props) {
  const top3 = [...molecules].sort((a, b) => a.rank - b.rank).slice(0, 3);
  const best = molecules.length ? Math.min(...molecules.map((m) => m.binding_affinity)) : null;
  const safePassed = molecules.filter((m) => {
    const admet = m.admet_profile;
    if (!admet) return false;
    return admet.herg_inhibitor < 0.5 && admet.ames_mutagenicity < 0.5;
  }).length;
  const pocketContacts = variantData?.pocket ? 8 : 0;

  return (
    <div className="flex flex-col gap-6 py-6">
      {/* Metric cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <MetricCard value={molecules.length} label="Candidates generated" />
        <MetricCard
          value={best != null ? best.toFixed(2) : '—'}
          label="Best binding (kcal/mol)"
          accent={best != null && best < -8}
          indicator={best != null ? (best < -8 ? 'good' : 'moderate') : 'none'}
          sub={best != null ? (best < -8 ? 'Strong binder' : best < -6 ? 'Moderate' : 'Weak') : undefined}
        />
        <MetricCard
          value={safePassed}
          label="Pass safety filters"
          indicator={safePassed > molecules.length * 0.5 ? 'good' : 'moderate'}
          sub={`${Math.round(safePassed / Math.max(1, molecules.length) * 100)}% pass rate`}
        />
        <MetricCard value={pocketContacts || '—'} label="Pocket contacts" />
      </div>

      {/* Top 3 */}
      {top3.length > 0 && (
        <div className="border border-gray-800 rounded-xl overflow-hidden">
          <div className="px-5 py-3 border-b border-gray-800">
            <h2 className="text-xs font-medium uppercase tracking-widest text-gray-500">Top 3 Candidates</h2>
          </div>
          <div className="flex flex-col">
            {top3.map((mol, i) => (
              <div key={mol.id || mol.smiles} className={`px-5 py-4 flex flex-col gap-2 ${i < top3.length - 1 ? 'border-b border-gray-800' : ''}`}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-mono text-gray-600">#{i + 1}</span>
                    <span className="text-sm font-mono font-medium text-white">{mol.name}</span>
                    {mol.lipinski_pass ? (
                      <Badge variant="safe">Lipinski ✓</Badge>
                    ) : (
                      <Badge variant="caution">Lipinski ✗</Badge>
                    )}
                  </div>
                  <button
                    onClick={() => onSelectTab('candidates')}
                    className="text-xs text-emerald-500 hover:text-emerald-400 transition font-mono"
                  >
                    View details →
                  </button>
                </div>
                <div className="flex items-start gap-4 my-1">
                  {mol.smiles && (
                    <MoleculeView smiles={mol.smiles} name={mol.name} size={140} />
                  )}
                  {mol.admet_profile && (
                    <div className="flex-1 min-w-0">
                      <ADMETRadar admet={mol.admet_profile} compact />
                    </div>
                  )}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                  <div className="flex items-center gap-2">
                    <span className="text-gray-600">Binding</span>
                    <ScoreDots value={normalizeBinding(mol.binding_affinity)} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-gray-600">Safety</span>
                    <ScoreDots value={normalizeSafety(mol)} />
                  </div>
                  <div>
                    <span className="text-gray-600">Vina: </span>
                    <span className="text-emerald-400">{mol.binding_affinity.toFixed(2)}</span>
                  </div>
                  <div>
                    <span className="text-gray-600">QED: </span>
                    <span className="text-white">{mol.qed_score.toFixed(3)}</span>
                  </div>
                </div>
                {variantData?.mutation_impact?.nearby_residues?.length ? (
                  <div className="flex items-center gap-1 flex-wrap">
                    <span className="text-xs text-gray-600 font-mono">Contacts:</span>
                    {variantData.mutation_impact.nearby_residues.slice(0, 4).map((r, j) => (
                      <span key={j} className="text-xs font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-300 border border-gray-700">
                        {r.residue}{r.position}
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Property Distributions */}
      {molecules.length > 0 && (
        <PropertyDistributions molecules={molecules} />
      )}

      {/* Chemical Space */}
      {molecules.length > 0 && (
        <ChemicalSpacePlot molecules={molecules} />
      )}

      {/* Top Candidates Comparison */}
      {molecules.length > 1 && (
        <CandidateComparison molecules={molecules} />
      )}

      {/* Pharmacophore + Mutation Impact */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Pharmacophore placeholder */}
        <div className="border border-gray-800 rounded-xl p-5">
          <h3 className="text-xs font-medium uppercase tracking-widest text-gray-500 mb-4">Pharmacophore</h3>
          <div className="flex flex-col gap-2 text-sm font-mono">
            {[
              { label: '3× Hydrophobic', color: 'text-amber-400' },
              { label: '3× Aromatic', color: 'text-purple-400' },
              { label: '2× H-bond acceptor', color: 'text-blue-400' },
              { label: '1× H-bond donor', color: 'text-cyan-400' },
              { label: '1× Positive ionizable', color: 'text-emerald-400' },
            ].map((item) => (
              <div key={item.label} className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full bg-current ${item.color}`} />
                <span className={item.color}>{item.label}</span>
              </div>
            ))}
            <p className="text-xs text-gray-600 mt-2">10 consensus features</p>
          </div>
        </div>

        {/* Mutation Impact */}
        {variantData ? (
          <VariantSummary data={variantData} />
        ) : (
          <div className="border border-gray-800 rounded-xl p-5 flex items-center justify-center">
            <p className="text-sm text-gray-600 font-mono">No variant data available</p>
          </div>
        )}
      </div>
    </div>
  );
}
