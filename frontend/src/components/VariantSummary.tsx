import type { VariantAnalysis } from '../types';

interface Props {
  data: VariantAnalysis;
}

const severityColors = {
  radical: 'bg-red-900/50 text-red-400 border-red-800',
  'non-conservative': 'bg-amber-900/50 text-amber-400 border-amber-800',
  conservative: 'bg-blue-900/50 text-blue-400 border-blue-800',
};

export function VariantSummary({ data }: Props) {
  const impact = data.mutation_impact;
  const pocket = data.pocket;

  return (
    <div className="flex flex-col gap-3">
      {/* Core variant info */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
        <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest mb-4">Variant Analysis</h3>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div>
            <p className="text-xs text-gray-600 font-mono uppercase">Gene</p>
            <p className="text-white font-mono mt-1">{data.gene}</p>
          </div>
          <div>
            <p className="text-xs text-gray-600 font-mono uppercase">Variant</p>
            <p className="text-white font-mono mt-1">{data.variant}</p>
          </div>
          {data.uniprot_id && (
            <div>
              <p className="text-xs text-gray-600 font-mono uppercase">UniProt</p>
              <p className="text-blue-400 font-mono mt-1">{data.uniprot_id}</p>
            </div>
          )}
          {data.pathogenicity_score !== null && (
            <div>
              <p className="text-xs text-gray-600 font-mono uppercase">Pathogenicity</p>
              <p className={`font-mono mt-1 ${
                (data.pathogenicity_score ?? 0) > 0.7 ? 'text-red-400' :
                (data.pathogenicity_score ?? 0) > 0.4 ? 'text-amber-400' : 'text-emerald-400'
              }`}>
                {(data.pathogenicity_score! * 100).toFixed(1)}%
              </p>
            </div>
          )}
          {data.clinical_significance && (
            <div>
              <p className="text-xs text-gray-600 font-mono uppercase">Clinical</p>
              <p className="text-gray-300 font-mono mt-1 text-sm">{data.clinical_significance}</p>
            </div>
          )}
          {data.population_frequency !== null && (
            <div>
              <p className="text-xs text-gray-600 font-mono uppercase">Pop. Frequency</p>
              <p className="text-gray-300 font-mono mt-1">
                {data.population_frequency !== null ? `${(data.population_frequency * 100).toFixed(4)}%` : 'N/A'}
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Mutation Impact + Pocket side-by-side if available */}
      {(impact || pocket) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {impact && (
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
              <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest mb-3">Mutation Impact</h3>
              <div className="flex items-center gap-3 mb-3">
                {/* WT → MUT */}
                <span className="font-mono text-lg text-gray-300">
                  {impact.wt_residue}
                  <span className="text-gray-600 text-base mx-1">→</span>
                  {impact.mutant_residue}
                </span>
                <span className={`text-xs px-2 py-0.5 rounded border font-mono uppercase ${severityColors[impact.severity]}`}>
                  {impact.severity}
                </span>
              </div>
              <p className="text-xs text-gray-600 font-mono mb-1">Position {impact.position}</p>
              {impact.secondary_structure && (
                <p className="text-xs text-gray-500 font-mono mb-2">Structure: {impact.secondary_structure}</p>
              )}
              {impact.solvent_accessible !== undefined && (
                <p className="text-xs text-gray-500 font-mono mb-2">
                  Solvent accessible: <span className={impact.solvent_accessible ? 'text-emerald-400' : 'text-gray-400'}>{impact.solvent_accessible ? 'Yes' : 'No'}</span>
                </p>
              )}
              {impact.nearby_residues.length > 0 && (
                <div>
                  <p className="text-xs text-gray-600 font-mono uppercase mb-1.5">Nearby residues</p>
                  <div className="flex flex-wrap gap-1">
                    {impact.nearby_residues.map((r, i) => (
                      <span key={i} className="text-xs font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-300 border border-gray-700">
                        {r.chain}{r.position} {r.residue} <span className="text-gray-500">{r.distance_angstrom.toFixed(1)}Å</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {pocket && (
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
              <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest mb-3">Binding Pocket</h3>
              <div className="mb-3">
                <p className="text-xs text-gray-600 font-mono uppercase mb-0.5">Pocket #{pocket.pocket_id}</p>
              </div>
              <div className="mb-3">
                <p className="text-xs text-gray-600 font-mono uppercase mb-1">Druggability</p>
                <div className="flex items-center gap-2">
                  <div className="flex-1 h-2 bg-gray-800 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        pocket.druggability > 0.7 ? 'bg-emerald-500' :
                        pocket.druggability > 0.4 ? 'bg-amber-500' : 'bg-red-500'
                      }`}
                      style={{ width: `${pocket.druggability * 100}%` }}
                    />
                  </div>
                  <span className="font-mono text-sm text-gray-300 w-10 text-right">{pocket.druggability.toFixed(2)}</span>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs text-gray-600 font-mono uppercase">Radius</p>
                  <p className="text-gray-300 font-mono mt-0.5">{pocket.radius.toFixed(1)} Å</p>
                </div>
                <div>
                  <p className="text-xs text-gray-600 font-mono uppercase">Dist. to mutation</p>
                  <p className="text-gray-300 font-mono mt-0.5">{pocket.distance_to_mutation.toFixed(1)} Å</p>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
