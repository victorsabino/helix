import { useEffect, useState } from 'react';
import { fetchDossier, type DossierResponse } from '../../api/benchmark';

interface Props {
  smiles: string;
  targetGene?: string | null;
  onClose: () => void;
}

function axisColor(passed: boolean | null): string {
  if (passed === null) return 'bg-gray-50 text-gray-600 border-gray-200';
  return passed
    ? 'bg-blue-50 text-blue-700 border-blue-200'
    : 'bg-orange-50 text-orange-700 border-orange-200';
}

function axisIcon(passed: boolean | null): string {
  if (passed === null) return '○'; // skipped — neutral, not a fail
  return passed ? '✓' : '✗';
}

// Acceptance dossier modal — shows the 7-axis vector judge result for a
// candidate SMILES alongside the deterministic chemistry facts. Mirrors
// the end-game agent design (memory 86FB4E9F, recommendation #4).
export function DossierModal({ smiles, targetGene, onClose }: Props) {
  const [data, setData] = useState<DossierResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchDossier(smiles, targetGene ?? undefined)
      .then((d) => {
        if (cancelled) return;
        setData(d);
      })
      .catch((e) => {
        if (!cancelled) setError(String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [smiles, targetGene]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dossier-title"
      data-testid="dossier-modal"
    >
      <div className="w-full max-w-2xl bg-white rounded-xl shadow-2xl overflow-hidden flex flex-col max-h-[85vh]">
        <div className="px-5 py-3 border-b border-gray-200 flex items-center justify-between shrink-0">
          <div className="min-w-0">
            <h2 id="dossier-title" className="text-base font-semibold text-gray-900">
              Acceptance dossier
            </h2>
            <p className="text-[10px] text-gray-500 font-mono truncate" title={smiles}>
              {smiles}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-gray-400 hover:text-gray-700"
            aria-label="Close dossier"
          >
            ✕
          </button>
        </div>
        <div className="overflow-y-auto p-5 space-y-4">
          {loading && (
            <div className="text-sm text-gray-500 italic">Computing 7 axes…</div>
          )}
          {error && (
            <div className="text-sm text-orange-700 border border-orange-200 bg-orange-50 rounded p-3">
              {error}
            </div>
          )}
          {data && data.report.valid && (
            <>
              {/* 2D structure depiction + overall score */}
              <div className="flex items-start gap-4">
                <div
                  className="shrink-0 w-40 h-32 bg-gray-50 rounded border border-gray-100 flex items-center justify-center overflow-hidden"
                  data-testid="dossier-structure"
                >
                  <img
                    src={`/api/mol/svg?smiles=${encodeURIComponent(data.report.canonical_smiles || smiles)}&width=160&height=128`}
                    alt="Molecule structure"
                    className="max-w-full max-h-full"
                    loading="lazy"
                  />
                </div>
                <div className="flex-1">
                  <div className="text-xs uppercase tracking-wider text-gray-500 font-mono">
                    Overall
                  </div>
                  <div
                    className={`text-2xl font-bold ${data.report.overall_pass ? 'text-blue-700' : 'text-amber-700'}`}
                    data-testid="dossier-overall"
                  >
                    {data.report.axes_passed}/{data.report.axes_total} passed
                  </div>
                  <div className="text-[10px] font-mono text-gray-400 mt-1">
                    <div>{data.platform_version}</div>
                    <div>{data.report.target_gene || 'no target'}</div>
                    <div className="truncate" title={data.report.canonical_smiles}>
                      {data.report.canonical_smiles}
                    </div>
                  </div>
                </div>
              </div>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
                  Acceptance axes
                </h3>
                <ul className="space-y-1.5" data-testid="dossier-axes">
                  {data.report.axes.map((a) => (
                    <li
                      key={a.name}
                      className={`flex items-start gap-2 px-3 py-2 rounded border ${axisColor(a.passed)}`}
                      data-testid={`dossier-axis-${a.name}`}
                    >
                      <span className="font-mono text-base shrink-0">{axisIcon(a.passed)}</span>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-xs">{a.name}</span>
                          <span className="text-xs font-mono">
                            {a.value === null ? '—' : String(a.value)}
                            <span className="opacity-60 ml-1">
                              (≤{a.threshold})
                            </span>
                          </span>
                        </div>
                        <div className="text-[10px] opacity-80 mt-0.5">{a.detail}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
                  Chemistry facts (RDKit-grounded)
                </h3>
                <div className="text-xs space-y-1">
                  <div>
                    <span className="text-gray-500">Scaffold:</span>{' '}
                    <span className="font-mono">{data.chemistry_facts.scaffold_class}</span>
                  </div>
                  <div>
                    <span className="text-gray-500">Rings:</span>{' '}
                    <span className="font-mono">
                      {data.chemistry_facts.ring_systems.join(', ') || '(none)'}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500">Groups:</span>{' '}
                    <span className="font-mono">
                      {data.chemistry_facts.functional_groups.join(', ') || '(none)'}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500">Formula:</span>{' '}
                    <span className="font-mono">{data.chemistry_facts.formula}</span>{' '}
                    <span className="text-gray-400">MW {data.chemistry_facts.mw}</span>{' '}
                    <span className="text-gray-400">QED {data.chemistry_facts.qed.toFixed(2)}</span>
                  </div>
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
                  Properties
                </h3>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] font-mono">
                  {Object.entries(data.report.properties).map(([k, v]) => (
                    <div key={k}>
                      <span className="text-gray-500">{k}:</span> {String(v)}
                    </div>
                  ))}
                </div>
              </section>
            </>
          )}
        </div>
        <div className="px-5 py-3 border-t border-gray-100 flex justify-end shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="text-xs px-4 py-2 rounded-md bg-gray-100 hover:bg-gray-200 text-gray-700"
            data-testid="dossier-close"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
