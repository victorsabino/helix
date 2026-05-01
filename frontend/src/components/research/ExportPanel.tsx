import type { Molecule } from '../../types';

interface Props {
  molecules: Molecule[];
  jobId: string;
}

function downloadText(content: string, filename: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function toCSV(molecules: Molecule[]): string {
  const headers = [
    'Rank', 'Name', 'SMILES', 'Mol Weight', 'LogP', 'HBD', 'HBA',
    'QED Score', 'SA Score', 'Binding Affinity', 'Lipinski Pass',
    'hERG', 'AMES', 'DILI', 'Bioavailability', 'BBB',
  ];
  const rows = molecules.map((m) => [
    m.rank,
    m.name,
    `"${m.smiles}"`,
    m.mol_weight.toFixed(2),
    m.logp.toFixed(2),
    m.hbd,
    m.hba,
    m.qed_score.toFixed(4),
    m.sa_score.toFixed(4),
    m.binding_affinity.toFixed(4),
    m.lipinski_pass ? 'TRUE' : 'FALSE',
    m.admet_profile?.herg_inhibitor?.toFixed(3) ?? '',
    m.admet_profile?.ames_mutagenicity?.toFixed(3) ?? '',
    m.admet_profile?.dili_risk?.toFixed(3) ?? '',
    m.admet_profile?.bioavailability?.toFixed(3) ?? '',
    m.admet_profile?.bbb_penetration?.toFixed(3) ?? '',
  ]);
  return [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
}

function toSDF(molecules: Molecule[]): string {
  return molecules
    .filter((m) => m.sdf_data)
    .map((m) => m.sdf_data!)
    .join('\n$$$$\n') + '\n$$$$\n';
}

export function ExportPanel({ molecules, jobId }: Props) {
  const hasSDF = molecules.some((m) => m.sdf_data);

  const handleCSV = () => {
    downloadText(toCSV(molecules), `drug-candidates-${jobId.slice(0, 8)}.csv`, 'text/csv');
  };

  const handleJSON = () => {
    downloadText(JSON.stringify(molecules, null, 2), `drug-candidates-${jobId.slice(0, 8)}.json`, 'application/json');
  };

  const handleSDF = () => {
    if (!hasSDF) return;
    downloadText(toSDF(molecules), `drug-candidates-${jobId.slice(0, 8)}.sdf`, 'chemical/x-mdl-sdfile');
  };

  const handlePrint = () => {
    window.print();
  };

  const handleCopyLink = () => {
    navigator.clipboard.writeText(window.location.href);
  };

  const buttonClass = (disabled?: boolean) =>
    `flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium transition-all border ${
      disabled
        ? 'border-gray-100 text-gray-300 cursor-not-allowed bg-gray-50'
        : 'border-gray-200 text-gray-700 hover:bg-emerald-50 hover:border-emerald-300 hover:text-emerald-700 bg-white'
    }`;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-5">
      <div className="mb-4">
        <h2 className="text-sm font-semibold text-gray-900">Export</h2>
        <p className="text-xs text-gray-500 mt-0.5">{molecules.length} candidates ready for export</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <button onClick={handleCSV} className={buttonClass()}>
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
          </svg>
          CSV
        </button>

        <button onClick={handleJSON} className={buttonClass()}>
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M17.25 6.75L22.5 12l-5.25 5.25m-10.5 0L1.5 12l5.25-5.25m7.5-3l-4.5 16.5" />
          </svg>
          JSON
        </button>

        <button
          onClick={handleSDF}
          disabled={!hasSDF}
          title={hasSDF ? 'Download SDF file' : 'No 3D structure data available'}
          className={buttonClass(!hasSDF)}
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 7.5l-9-5.25L3 7.5m18 0l-9 5.25m9-5.25v9l-9 5.25M3 7.5l9 5.25M3 7.5v9l9 5.25m0-9v9" />
          </svg>
          SDF {!hasSDF && <span className="text-xs">(n/a)</span>}
        </button>

        <button onClick={handlePrint} className={buttonClass()}>
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6.72 13.829c-.24.03-.48.062-.72.096m.72-.096a42.415 42.415 0 0110.56 0m-10.56 0L6.34 18m10.94-4.171c.24.03.48.062.72.096m-.72-.096L17.66 18m0 0l.229 2.523a1.125 1.125 0 01-1.12 1.227H7.231c-.662 0-1.18-.568-1.12-1.227L6.34 18m11.318 0h1.091A2.25 2.25 0 0021 15.75V9.456c0-1.081-.768-2.015-1.837-2.175a48.055 48.055 0 00-1.913-.247M6.34 18H5.25A2.25 2.25 0 013 15.75V9.456c0-1.081.768-2.015 1.837-2.175a48.056 48.056 0 011.913-.247m10.5 0a48.536 48.536 0 00-10.5 0m10.5 0V3.375c0-.621-.504-1.125-1.125-1.125h-8.25c-.621 0-1.125.504-1.125 1.125v3.659M18 10.5h.008v.008H18V10.5zm-3 0h.008v.008H15V10.5z" />
          </svg>
          Print / PDF
        </button>

        <button onClick={handleCopyLink} className={buttonClass()}>
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M13.19 8.688a4.5 4.5 0 011.242 7.244l-4.5 4.5a4.5 4.5 0 01-6.364-6.364l1.757-1.757m13.35-.622l1.757-1.757a4.5 4.5 0 00-6.364-6.364l-4.5 4.5a4.5 4.5 0 001.242 7.244" />
          </svg>
          Copy link
        </button>
      </div>
    </div>
  );
}
