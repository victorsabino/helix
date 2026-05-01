import type { VariantAnalysis } from '../../types';
import { ProteinViewer } from '../ProteinViewer';
import { getProteinPdbUrl } from '../../api/client';

interface Props {
  jobId: string;
  variantData: VariantAnalysis | null;
}

export function StructureTab({ jobId, variantData }: Props) {
  const pdbUrl = getProteinPdbUrl(jobId);
  const impact = variantData?.mutation_impact;
  const pocket = variantData?.pocket;

  return (
    <div className="flex flex-col gap-6 py-6">
      {/* Viewer — Mol* provides its own controls (representation, sequence, selection) */}
      <ProteinViewer pdbUrl={pdbUrl} show={true} />

      {/* Info grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm font-mono">
        {pocket && (
          <div className="border border-gray-200 rounded-xl p-4">
            <p className="text-xs text-gray-500 uppercase tracking-widest mb-3">Pocket residues</p>
            <div className="flex flex-wrap gap-1">
              {variantData?.mutation_impact?.nearby_residues?.map((r, i) => (
                <span key={i} className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-700 border border-gray-200 text-xs">
                  {r.residue}{r.position}
                </span>
              )) ?? <span className="text-gray-400 text-xs">No data</span>}
            </div>
          </div>
        )}

        {impact && (
          <div className="border border-gray-200 rounded-xl p-4">
            <p className="text-xs text-gray-500 uppercase tracking-widest mb-3">Mutation</p>
            <p className="text-gray-700">
              {impact.wt_residue}{impact.position}
              <span className="text-gray-400 mx-1">{'\u2192'}</span>
              <span className="text-red-600">{impact.mutant_residue}</span>
              <span className="text-gray-400 text-xs ml-1">({impact.severity})</span>
            </p>
          </div>
        )}

        {variantData && (
          <div className="border border-gray-200 rounded-xl p-4">
            <p className="text-xs text-gray-500 uppercase tracking-widest mb-3">Source</p>
            <p className="text-gray-700 text-xs">
              {variantData.details?.pdb_id
                ? `PDB: ${variantData.details.pdb_id}`
                : variantData.uniprot_id
                ? `UniProt: ${variantData.uniprot_id}`
                : 'AlphaFold predicted'}
            </p>
            {typeof variantData.details?.plddt === 'number' && (
              <p className="text-gray-400 text-xs mt-1">pLDDT: {variantData.details.plddt.toFixed(1)}</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
