import type { Molecule } from '../types';

interface Props {
  molecules: Molecule[];
  jobId: string;
}

function downloadFile(content: string, filename: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function exportCSV(molecules: Molecule[]) {
  const headers = ['Rank', 'Name', 'SMILES', 'Affinity (kcal/mol)', 'QED', 'SA Score', 'Lipinski', 'MW', 'LogP', 'HBD', 'HBA', 'TPSA', 'hERG', 'AMES', 'Bioavailability'];
  const rows = molecules.map((m) => [
    m.rank,
    `"${m.name}"`,
    `"${m.smiles}"`,
    m.binding_affinity.toFixed(3),
    m.qed_score.toFixed(4),
    m.sa_score.toFixed(3),
    m.lipinski_pass ? 'PASS' : 'FAIL',
    m.mol_weight.toFixed(2),
    m.logp.toFixed(3),
    m.hbd,
    m.hba,
    m.tpsa?.toFixed(2) ?? '',
    m.admet_profile?.herg_inhibitor.toFixed(4) ?? '',
    m.admet_profile?.ames_mutagenicity.toFixed(4) ?? '',
    m.admet_profile?.bioavailability.toFixed(4) ?? '',
  ]);
  const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
  downloadFile(csv, 'candidates.csv', 'text/csv');
}

function exportSDF(molecules: Molecule[]) {
  const hasSDF = molecules.some((m) => m.sdf_data);
  if (!hasSDF) {
    alert('No SDF structure data available for this run.');
    return;
  }
  // SDF with property tags for each molecule
  const sdf = molecules
    .filter((m) => m.sdf_data)
    .map((m) => {
      let block = m.sdf_data!;
      // Add property tags
      const props: Record<string, string | number> = {
        Name: m.name, Rank: m.rank,
        'Binding_Affinity_kcal_mol': m.binding_affinity,
        QED: m.qed_score, SA_Score: m.sa_score,
        MW: m.mol_weight, LogP: m.logp,
        Lipinski: m.lipinski_pass ? 'PASS' : 'FAIL',
        HBD: m.hbd, HBA: m.hba,
      };
      if (m.admet_profile) {
        for (const [k, v] of Object.entries(m.admet_profile)) {
          props[`ADMET_${k}`] = typeof v === 'number' ? Number(v.toFixed(4)) : v;
        }
      }
      for (const [k, v] of Object.entries(props)) {
        block += `\n> <${k}>\n${v}\n`;
      }
      return block + '\n$$$$\n';
    })
    .join('');
  downloadFile(sdf, 'candidates.sdf', 'chemical/x-mdl-sdfile');
}

function exportJSON(molecules: Molecule[], jobId: string) {
  const data = { job_id: jobId, exported_at: new Date().toISOString(), molecules };
  downloadFile(JSON.stringify(data, null, 2), 'report.json', 'application/json');
}

export function ExportButtons({ molecules, jobId }: Props) {
  const btnClass = "text-xs px-3 py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-600 hover:text-gray-900 transition border border-gray-200 font-mono";
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <span className="text-xs text-gray-400 font-mono uppercase mr-1">Export:</span>
      <button onClick={() => exportCSV(molecules)} className={btnClass}>CSV</button>
      <button onClick={() => exportSDF(molecules)} className={btnClass}>SDF</button>
      <button onClick={() => exportJSON(molecules, jobId)} className={btnClass}>JSON</button>
      <button onClick={() => window.print()} className={btnClass}>PDF</button>
    </div>
  );
}
