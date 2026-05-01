import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getTarget } from '../api/client';
import type { TargetInfo } from '../api/client';
import { LiteraturePanel } from '../components/research/LiteraturePanel';
import { ClinicalTrials } from '../components/research/ClinicalTrials';

type Tab = 'overview' | 'pharmacogenomics' | 'variants' | 'literature' | 'trials';

function StatCard({ value, label }: { value: string | number; label: string }) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4 flex flex-col gap-1 shadow-sm">
      <span className="text-2xl font-bold text-gray-900 font-mono">{value}</span>
      <span className="text-xs text-gray-500">{label}</span>
    </div>
  );
}

function ClinVarSig({ sig }: { sig: string }) {
  const s = sig.toLowerCase();
  if (s.includes('pathogenic') && !s.includes('likely')) {
    return <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-red-50 text-red-700 border border-red-200">{sig}</span>;
  }
  if (s.includes('likely pathogenic')) {
    return <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-orange-50 text-orange-700 border border-orange-200">{sig}</span>;
  }
  if (s.includes('benign')) {
    return <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">{sig}</span>;
  }
  return <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200">{sig}</span>;
}

function CPICLevelBadge({ level }: { level: string }) {
  const colors: Record<string, string> = {
    A: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    B: 'bg-blue-50 text-blue-700 border-blue-200',
    C: 'bg-yellow-50 text-yellow-700 border-yellow-200',
    D: 'bg-gray-100 text-gray-600 border-gray-200',
  };
  const cls = colors[level] ?? 'bg-gray-100 text-gray-600 border-gray-200';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${cls}`}>
      Level {level}
    </span>
  );
}

export function TargetPage() {
  const { gene } = useParams<{ gene: string }>();
  const navigate = useNavigate();
  const [target, setTarget] = useState<TargetInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>('overview');

  useEffect(() => {
    if (!gene) return;
    setLoading(true);
    setError(null);
    getTarget(gene)
      .then(setTarget)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load target'))
      .finally(() => setLoading(false));
  }, [gene]);

  const tabs: { key: Tab; label: string }[] = [
    { key: 'overview', label: 'Overview' },
    { key: 'pharmacogenomics', label: 'Pharmacogenomics' },
    { key: 'variants', label: 'Variants' },
    { key: 'literature', label: 'Literature' },
    { key: 'trials', label: 'Trials' },
  ];

  return (
    <div className="flex flex-col gap-6 max-w-5xl mx-auto">
      {/* Back */}
      <button
        onClick={() => navigate('/targets')}
        className="self-start flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 transition font-mono"
      >
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
        </svg>
        Targets
      </button>

      {loading ? (
        <div className="flex items-center gap-3 py-16 text-gray-400">
          <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-sm">Loading {gene}…</span>
        </div>
      ) : error ? (
        <div className="text-sm text-red-500 py-8">{error}</div>
      ) : target ? (
        <>
          {/* Header */}
          <div className="bg-white border border-gray-200 rounded-2xl p-6 shadow-sm">
            <div className="flex items-start justify-between flex-wrap gap-4">
              <div>
                <h1 className="text-3xl font-bold text-gray-900 font-mono">{target.gene}</h1>
                <div className="flex items-center flex-wrap gap-3 mt-2 text-sm text-gray-500">
                  {target.uniprot && (
                    <a
                      href={`https://www.uniprot.org/uniprot/${typeof target.uniprot === 'object' ? (target.uniprot as Record<string, string>).id : target.uniprot}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-blue-600 hover:text-blue-700 font-mono transition"
                    >
                      UniProt: {typeof target.uniprot === 'object' ? (target.uniprot as Record<string, string>).id : String(target.uniprot)}
                    </a>
                  )}
                  {target.cpic_drugs && (
                    <span>{target.cpic_drugs.length} CPIC drugs</span>
                  )}
                  {target.clinvar_variants && (
                    <span>{target.clinvar_variants.length} ClinVar variants</span>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {target.structure && (
                  <a
                    href={target.structure}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-4 py-2 text-sm rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 transition font-mono"
                  >
                    View Structure
                  </a>
                )}
                <button
                  onClick={() => setActiveTab('literature')}
                  className="px-4 py-2 text-sm rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 transition font-mono"
                >
                  Search PubMed
                </button>
                <button
                  onClick={() => setActiveTab('trials')}
                  className="px-4 py-2 text-sm rounded-lg border border-gray-200 text-gray-700 hover:bg-gray-50 transition font-mono"
                >
                  Find Trials
                </button>
              </div>
            </div>
          </div>

          {/* Tabs */}
          <div className="flex items-center gap-1 border-b border-gray-200">
            {tabs.map((t) => (
              <button
                key={t.key}
                onClick={() => setActiveTab(t.key)}
                className={`px-4 py-2.5 text-sm font-medium transition-colors border-b-2 -mb-px ${
                  activeTab === t.key
                    ? 'border-emerald-500 text-gray-900'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Tab content */}
          <div className="pb-12">
            {activeTab === 'overview' && (
              <div className="flex flex-col gap-6">
                {/* Stats */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <StatCard value={target.cpic_drugs?.length ?? '—'} label="CPIC Drugs" />
                  <StatCard value={target.clinvar_variants?.length ?? '—'} label="ClinVar Variants" />
                  <StatCard value={target.literature_count ?? '—'} label="Papers" />
                  <StatCard value={target.trials_count ?? '—'} label="Clinical Trials" />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  {/* Structure */}
                  <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
                    <h3 className="text-xs font-semibold uppercase tracking-widest text-gray-400 mb-4">3D Structure</h3>
                    {target.structure ? (
                      <div className="flex flex-col gap-3">
                        <div className="bg-gray-50 rounded-lg h-40 flex items-center justify-center border border-gray-200">
                          <div className="text-center">
                            <svg className="w-10 h-10 text-gray-300 mx-auto mb-2" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15.3M14.25 3.104c.251.023.501.05.75.082M19.8 15.3l-1.57.393A9.065 9.065 0 0112 15a9.065 9.065 0 00-6.23-.693L5 14.5m14.8.8l1.402 1.402c1.232 1.232.65 3.318-1.067 3.611A48.309 48.309 0 0112 21c-2.773 0-5.491-.235-8.135-.687-1.718-.293-2.3-2.379-1.067-3.61L5 14.5" />
                            </svg>
                            <p className="text-sm text-gray-400">AlphaFold structure available</p>
                          </div>
                        </div>
                        <a
                          href={target.structure}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-center text-sm text-emerald-600 hover:text-emerald-700 transition font-mono"
                        >
                          Open in AlphaFold DB →
                        </a>
                      </div>
                    ) : (
                      <div className="bg-gray-50 rounded-lg h-40 flex items-center justify-center border border-gray-200">
                        <p className="text-sm text-gray-400">No structure available</p>
                      </div>
                    )}
                  </div>

                  {/* Key Variants */}
                  <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm">
                    <h3 className="text-xs font-semibold uppercase tracking-widest text-gray-400 mb-4">Key Variants</h3>
                    {target.clinvar_variants && target.clinvar_variants.length > 0 ? (
                      <div className="flex flex-col gap-2">
                        {target.clinvar_variants.slice(0, 6).map((v, i) => (
                          <div key={i} className="flex items-center justify-between gap-2 py-1.5 border-b border-gray-100 last:border-b-0">
                            <span className="text-sm font-mono text-gray-800">{v.name || v.variant_id}</span>
                            <ClinVarSig sig={v.significance || 'Unknown'} />
                          </div>
                        ))}
                        {target.clinvar_variants.length > 6 && (
                          <button
                            onClick={() => setActiveTab('variants')}
                            className="text-xs text-emerald-600 hover:text-emerald-700 transition font-mono mt-1 text-left"
                          >
                            View all {target.clinvar_variants.length} variants →
                          </button>
                        )}
                      </div>
                    ) : (
                      <p className="text-sm text-gray-400">No ClinVar variants available</p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'pharmacogenomics' && (
              <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
                <div className="px-5 py-3 border-b border-gray-100">
                  <h2 className="text-sm font-semibold text-gray-700">CPIC Drug Interactions</h2>
                </div>
                {target.cpic_drugs && target.cpic_drugs.length > 0 ? (
                  <div className="divide-y divide-gray-100">
                    {target.cpic_drugs.map((drug, i) => {
                      const drugName = typeof drug === 'string' ? drug : (drug.drug ?? String(i));
                      const level = typeof drug === 'string' ? undefined : drug.level;
                      const rec = typeof drug === 'string' ? undefined : drug.recommendation;
                      return (
                        <div key={i} className="px-5 py-4 flex items-start gap-4">
                          <div className="flex-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="font-medium text-gray-900 text-sm">{drugName}</span>
                              {level && <CPICLevelBadge level={level} />}
                            </div>
                            {rec && (
                              <p className="text-xs text-gray-500 mt-1">{rec}</p>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="px-5 py-12 text-center text-gray-400 text-sm">
                    No CPIC drug interactions found
                  </div>
                )}
              </div>
            )}

            {activeTab === 'variants' && (
              <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
                <div className="px-5 py-3 border-b border-gray-100">
                  <h2 className="text-sm font-semibold text-gray-700">
                    ClinVar Variants
                    {target.clinvar_variants && (
                      <span className="ml-2 text-gray-400 font-normal">{target.clinvar_variants.length} total</span>
                    )}
                  </h2>
                </div>
                {target.clinvar_variants && target.clinvar_variants.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="bg-gray-50 border-b border-gray-100">
                          <th className="px-5 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Variant</th>
                          <th className="px-5 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Significance</th>
                          <th className="px-5 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Condition</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {target.clinvar_variants.map((v, i) => (
                          <tr key={i} className="hover:bg-gray-50 transition-colors">
                            <td className="px-5 py-3 font-mono text-gray-800">{v.name || v.variant_id}</td>
                            <td className="px-5 py-3"><ClinVarSig sig={v.significance || 'Unknown'} /></td>
                            <td className="px-5 py-3 text-gray-500 text-xs">{v.condition || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="px-5 py-12 text-center text-gray-400 text-sm">
                    No ClinVar variants found
                  </div>
                )}
              </div>
            )}

            {activeTab === 'literature' && (
              <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-gray-700 mb-4">PubMed Literature</h2>
                <LiteraturePanel query={target.gene} />
              </div>
            )}

            {activeTab === 'trials' && (
              <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm">
                <h2 className="text-sm font-semibold text-gray-700 mb-4">Clinical Trials</h2>
                <ClinicalTrials query={target.gene} />
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
