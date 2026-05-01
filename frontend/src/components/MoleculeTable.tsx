import { useState } from 'react';
import type { Molecule } from '../types';

interface Props {
  molecules: Molecule[];
  onSelect: (mol: Molecule) => void;
}

function AffinityBadge({ value }: { value: number }) {
  const color = value < -8 ? 'text-emerald-400' : value < -6 ? 'text-amber-400' : 'text-red-400';
  return <span className={`font-mono ${color}`}>{value.toFixed(2)}</span>;
}

function HERGBadge({ value }: { value: number }) {
  const color = value > 0.5 ? 'text-red-400' : value < 0.3 ? 'text-emerald-400' : 'text-amber-400';
  return <span className={`font-mono ${color}`}>{value.toFixed(2)}</span>;
}

function AMESBadge({ value }: { value: number }) {
  const positive = value > 0.5;
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full font-mono ${positive ? 'bg-red-900/50 text-red-400' : 'bg-emerald-900/50 text-emerald-400'}`}>
      {positive ? 'MUT' : 'SAFE'}
    </span>
  );
}

export function MoleculeTable({ molecules, onSelect }: Props) {
  const [selected, setSelected] = useState<string | null>(null);

  const handleSelect = (mol: Molecule) => {
    const key = mol.id || mol.smiles;
    setSelected(key);
    onSelect(mol);
  };

  if (molecules.length === 0) return null;

  const hasADMET = molecules.some((m) => m.admet_profile != null);

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-800">
        <h3 className="text-xs font-mono text-gray-400 uppercase tracking-widest">
          Candidate Molecules ({molecules.length})
        </h3>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-800">
              {[
                'Rank', 'Name', 'Affinity (kcal/mol)', 'QED', 'SA Score', 'Lipinski', 'MW',
                ...(hasADMET ? ['hERG', 'AMES', 'Bioavail.'] : []),
              ].map((h) => (
                <th key={h} className="px-4 py-2 text-left text-xs font-mono text-gray-500 uppercase tracking-wider">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...molecules].sort((a, b) => a.rank - b.rank).map((mol) => {
              const key = mol.id || mol.smiles;
              const isSelected = selected === key;
              const admet = mol.admet_profile;
              return (
                <tr
                  key={key}
                  onClick={() => handleSelect(mol)}
                  className={`border-b border-gray-800/50 cursor-pointer transition-colors ${
                    isSelected ? 'bg-blue-900/30' : 'hover:bg-gray-800/50'
                  }`}
                >
                  <td className="px-4 py-2.5 font-mono text-gray-400">#{mol.rank}</td>
                  <td className="px-4 py-2.5 text-white font-medium">{mol.name}</td>
                  <td className="px-4 py-2.5"><AffinityBadge value={mol.binding_affinity} /></td>
                  <td className="px-4 py-2.5 font-mono text-gray-300">{mol.qed_score.toFixed(3)}</td>
                  <td className="px-4 py-2.5 font-mono text-gray-300">{mol.sa_score.toFixed(2)}</td>
                  <td className="px-4 py-2.5">
                    <span className={`text-xs px-2 py-0.5 rounded-full font-mono ${
                      mol.lipinski_pass ? 'bg-emerald-900/50 text-emerald-400' : 'bg-red-900/50 text-red-400'
                    }`}>
                      {mol.lipinski_pass ? 'PASS' : 'FAIL'}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-gray-400">{mol.mol_weight.toFixed(1)}</td>
                  {hasADMET && (
                    <>
                      <td className="px-4 py-2.5">
                        {admet != null ? <HERGBadge value={admet.herg_inhibitor} /> : <span className="text-gray-600 font-mono">—</span>}
                      </td>
                      <td className="px-4 py-2.5">
                        {admet != null ? <AMESBadge value={admet.ames_mutagenicity} /> : <span className="text-gray-600 font-mono">—</span>}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-gray-300">
                        {admet != null ? admet.bioavailability.toFixed(2) : <span className="text-gray-600">—</span>}
                      </td>
                    </>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
