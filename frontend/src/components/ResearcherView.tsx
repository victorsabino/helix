import { useState } from 'react';
import type { Molecule, VariantAnalysis, Role } from '../types';
import { MoleculeTable } from './MoleculeTable';
import { ScoreRadar } from './ScoreRadar';
import { VariantSummary } from './VariantSummary';
import { ADMETPanel } from './ADMETPanel';
import { MutationViewer } from './MutationViewer';
import { ProteinViewer } from './ProteinViewer';
import { ExportButtons } from './ExportButtons';
import { ScoringWeights } from './ScoringWeights';
import { optimizeJob } from '../api/client';

interface Props {
  molecules: Molecule[];
  variantData: VariantAnalysis | null;
  jobId: string;
  showProtein: boolean;
  role: Role;
}

export function ResearcherView({ molecules, variantData, jobId, showProtein, role }: Props) {
  const [selectedMol, setSelectedMol] = useState<Molecule | null>(null);
  const [optimizing, setOptimizing] = useState(false);
  const [optimizeMsg, setOptimizeMsg] = useState<string | null>(null);
  const [weights, setWeights] = useState({ binding: 33, safety: 33, druglikeness: 34 });

  const handleOptimize = async () => {
    setOptimizing(true);
    try {
      await optimizeJob(jobId);
      setOptimizeMsg('Lead optimization triggered successfully.');
    } catch (e: any) {
      setOptimizeMsg(`Error: ${e.message}`);
    } finally {
      setOptimizing(false);
    }
  };

  const sortedMolecules = [...molecules].sort((a, b) => {
    // Apply custom scoring weights for biotech
    if (role === 'biotech') {
      const score = (m: Molecule) => {
        const admet = m.admet_profile;
        const binding = Math.max(0, (-m.binding_affinity - 4) / 8);
        const safety = admet ? (1 - admet.herg_inhibitor) * 0.5 + (1 - admet.ames_mutagenicity) * 0.5 : 0.5;
        const druglike = m.lipinski_pass ? m.qed_score : m.qed_score * 0.5;
        return (
          (binding * weights.binding + safety * weights.safety + druglike * weights.druglikeness) /
          (weights.binding + weights.safety + weights.druglikeness)
        );
      };
      return score(b) - score(a);
    }
    return a.rank - b.rank;
  });

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">
            {variantData?.gene ?? 'Analysis'}{' '}
            <span className="text-gray-400 font-normal">{variantData?.variant}</span>
          </h1>
          <p className="text-xs text-gray-600 font-mono mt-1">job: {jobId.slice(0, 8)}…</p>
        </div>
        <ExportButtons molecules={sortedMolecules} jobId={jobId} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ProteinViewer pdbUrl={`/api/proteins/${jobId}/pdb`} show={showProtein} />
        {variantData && <VariantSummary data={variantData} />}
      </div>

      {role === 'biotech' && (
        <ScoringWeights weights={weights} onChange={setWeights} />
      )}

      <MoleculeTable molecules={sortedMolecules} onSelect={setSelectedMol} />

      {selectedMol && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <ScoreRadar molecule={selectedMol} />
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
              <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest mb-3">SMILES</h3>
              <p className="font-mono text-xs text-gray-300 break-all leading-relaxed">
                {selectedMol.smiles}
              </p>
              <div className="mt-4 grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs text-gray-600 font-mono uppercase">LogP</p>
                  <p className="text-white font-mono mt-0.5">{selectedMol.logp.toFixed(2)}</p>
                </div>
                <div>
                  <p className="text-xs text-gray-600 font-mono uppercase">HBD / HBA</p>
                  <p className="text-white font-mono mt-0.5">{selectedMol.hbd} / {selectedMol.hba}</p>
                </div>
                {selectedMol.tpsa !== undefined && (
                  <div>
                    <p className="text-xs text-gray-600 font-mono uppercase">TPSA</p>
                    <p className="text-white font-mono mt-0.5">{selectedMol.tpsa.toFixed(1)} Å²</p>
                  </div>
                )}
                {selectedMol.rotatable_bonds !== undefined && (
                  <div>
                    <p className="text-xs text-gray-600 font-mono uppercase">Rot. Bonds</p>
                    <p className="text-white font-mono mt-0.5">{selectedMol.rotatable_bonds}</p>
                  </div>
                )}
              </div>
            </div>
          </div>

          {selectedMol.admet_profile && (
            <ADMETPanel admet={selectedMol.admet_profile} moleculeName={selectedMol.name} />
          )}

          {selectedMol.selectivity && (
            <MutationViewer selectivity={selectedMol.selectivity} moleculeName={selectedMol.name} />
          )}
        </div>
      )}

      {role === 'biotech' && (
        <div className="bg-gray-900 border border-purple-900 rounded-xl p-5">
          <h3 className="text-sm font-bold text-purple-300 mb-2">Lead Optimization</h3>
          <p className="text-xs text-gray-500 mb-4">
            Trigger the AI to generate optimized variants of the top candidates.
          </p>
          <button
            onClick={handleOptimize}
            disabled={optimizing}
            className="bg-purple-700 hover:bg-purple-600 disabled:bg-gray-700 disabled:text-gray-500 text-white font-medium px-4 py-2 rounded-lg transition text-sm"
          >
            {optimizing ? 'Triggering…' : 'Trigger Lead Optimization'}
          </button>
          {optimizeMsg && (
            <p className="text-xs text-gray-400 font-mono mt-2">{optimizeMsg}</p>
          )}
        </div>
      )}
    </div>
  );
}
