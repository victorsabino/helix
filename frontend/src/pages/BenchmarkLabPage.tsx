import { useEffect, useState, useCallback } from 'react';
import {
  fetchVersion,
  fetchGaps,
  fetchRuns,
  fetchRun,
  fetchVersions,
  fetchPlans,
  fetchSummary,
  generatePlan,
  runSuite,
  spawnDriverRun,
  type BenchmarkRun,
  type BenchmarkIteration,
  type BenchmarkGap,
  type PlatformVersion,
  type BenchmarkPlan,
  type SummaryResponse,
  type SummaryKind,
} from '../api/benchmark';
import { SummaryTable } from '../components/benchmark/SummaryTable';
import { toast } from '../components/ui/Toast';
import { LiveDriverPanel } from '../components/benchmark/LiveDriverPanel';
import { DossierModal } from '../components/benchmark/DossierModal';

// Helix Benchmark Lab — feedback loop driver UI.
// Reuses the same shared schema as the helix_bench CLI so backend, CLI,
// and UI are isomorphic.

function classColor(avgTan: number): string {
  if (avgTan >= 0.30) return 'bg-blue-50 text-blue-700 border-blue-200';
  if (avgTan >= 0.20) return 'bg-amber-50 text-amber-700 border-amber-200';
  return 'bg-orange-50 text-orange-700 border-orange-200';
}

function deltaColor(delta: number): string {
  if (delta > 0.005) return 'text-blue-700';
  if (delta < -0.005) return 'text-orange-700';
  return 'text-gray-500';
}

function deltaArrow(delta: number): string {
  if (delta > 0.005) return '↑';
  if (delta < -0.005) return '↓';
  return '→';
}

export function BenchmarkLabPage() {
  const [version, setVersion] = useState<string>('');
  const [gaps, setGaps] = useState<BenchmarkGap[]>([]);
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [versions, setVersions] = useState<PlatformVersion[]>([]);
  const [plans, setPlans] = useState<BenchmarkPlan[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [selectedRunDetail, setSelectedRunDetail] = useState<{
    run: BenchmarkRun;
    iterations: BenchmarkIteration[];
  } | null>(null);

  const [planning, setPlanning] = useState(false);
  const [running, setRunning] = useState(false);
  const [maxIters, setMaxIters] = useState(6);
  const [classFilter, setClassFilter] = useState<string>('');
  const [showSettings, setShowSettings] = useState(false);
  const [driverSession, setDriverSession] = useState<{
    sessionId: string;
    streamUrl: string;
  } | null>(null);
  const [driverDryRun, setDriverDryRun] = useState(true);
  const [driverMaxIterations, setDriverMaxIterations] = useState(1);
  const [dossierFor, setDossierFor] = useState<{ smiles: string; gene?: string } | null>(null);
  const [summaryKind, setSummaryKind] = useState<SummaryKind>('runs');
  const [summary, setSummary] = useState<SummaryResponse | null>(null);

  const refreshAll = useCallback(async () => {
    try {
      const [v, g, r, vs, p, s] = await Promise.all([
        fetchVersion(),
        fetchGaps(),
        fetchRuns(50),
        fetchVersions(),
        fetchPlans(10),
        fetchSummary(summaryKind, 50),
      ]);
      setVersion(v.version);
      setGaps(g.gaps);
      setRuns(r.runs);
      setVersions(vs.versions);
      setPlans(p.plans);
      setSummary(s);
    } catch (e) {
      toast(`Refresh failed: ${e}`, 'error');
    }
  }, [summaryKind]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (selectedRunId == null) {
      setSelectedRunDetail(null);
      return;
    }
    fetchRun(selectedRunId)
      .then(setSelectedRunDetail)
      .catch((e) => toast(`Run detail failed: ${e}`, 'error'));
  }, [selectedRunId]);

  async function handleGeneratePlan() {
    setPlanning(true);
    try {
      const p = await generatePlan();
      toast(`Plan generated: ${p.plan_id}`, 'success');
      await refreshAll();
    } catch (e) {
      toast(`Plan failed: ${e}`, 'error');
    } finally {
      setPlanning(false);
    }
  }

  async function handleRunSuite() {
    setRunning(true);
    try {
      const result = await runSuite(maxIters, classFilter || undefined);
      toast(`Suite recorded ${result.new_run_count} new runs`, 'success');
      await refreshAll();
    } catch (e) {
      toast(`Run failed: ${e}`, 'error');
    } finally {
      setRunning(false);
    }
  }

  async function handleRunWithClaude() {
    if (plans.length === 0) {
      toast('No plans yet — generate one first', 'error');
      return;
    }
    const latestPlan = plans[0];
    if (latestPlan.status !== 'pending') {
      toast(`Latest plan is "${latestPlan.status}", not pending. Generate a fresh one.`, 'error');
      return;
    }
    try {
      const resp = await spawnDriverRun({
        plan_id: latestPlan.plan_id,
        dry_run: driverDryRun,
        max_iterations: driverMaxIterations,
      });
      setDriverSession({ sessionId: resp.session_id, streamUrl: resp.stream_url });
      toast(`Driver spawned: ${resp.session_id}`, 'success');
    } catch (e) {
      toast(`Driver spawn failed: ${e}`, 'error');
    }
  }

  return (
    <div className="flex flex-col h-full bg-gray-50" data-testid="benchmark-lab">
      {/* Header */}
      <div className="border-b border-gray-200 bg-white px-4 md:px-6 py-2 md:py-3 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-blue-50 border border-blue-200">
            <svg className="w-5 h-5 text-blue-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
          </div>
          <div className="min-w-0">
            <h1 className="text-base md:text-lg font-semibold text-gray-900 truncate">
              Benchmark Lab
            </h1>
            <p className="text-xs text-gray-500 truncate font-mono" data-testid="platform-version">
              {version || 'loading…'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 md:gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setShowSettings(true)}
            className="px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-700"
            data-testid="settings-btn"
          >
            Settings
          </button>
          <button
            type="button"
            onClick={handleGeneratePlan}
            disabled={planning || running}
            className="px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 disabled:opacity-50"
            data-testid="generate-plan-btn"
          >
            {planning ? 'Planning…' : 'Generate Plan'}
          </button>
          <button
            type="button"
            onClick={handleRunSuite}
            disabled={planning || running}
            className="px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg bg-blue-500 hover:bg-blue-600 text-white disabled:opacity-50"
            data-testid="run-suite-btn"
          >
            {running ? 'Running…' : 'Run Suite'}
          </button>
          <button
            type="button"
            onClick={handleRunWithClaude}
            disabled={planning || running || driverSession !== null}
            className="px-2 md:px-3 py-1 md:py-1.5 text-xs rounded-lg bg-purple-500 hover:bg-purple-600 text-white disabled:opacity-50"
            data-testid="run-with-claude-btn"
            title="Spawn the headless Claude driver against the latest pending plan"
          >
            {driverSession ? 'Driver live' : 'Run via Claude'}
          </button>
        </div>
      </div>

      {/* Body — 3-column grid (collapses to stack on mobile) */}
      <div className="flex-1 overflow-hidden grid grid-cols-1 lg:grid-cols-12 gap-3 p-3 md:p-4">
        {/* Left: gaps + versions */}
        <div className="lg:col-span-3 flex flex-col gap-3 overflow-y-auto">
          <section className="bg-white rounded-lg border border-gray-200 p-3" data-testid="gaps-panel">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
              Gaps by class
            </h2>
            {gaps.length === 0 ? (
              <p className="text-xs text-gray-400 italic">No data yet — run the suite first.</p>
            ) : (
              <ul className="space-y-1.5">
                {gaps.map((g) => (
                  <li
                    key={g.mech_class}
                    className={`flex items-center justify-between text-xs px-2 py-1.5 rounded border ${classColor(g.avg_tan)}`}
                  >
                    <span className="font-medium truncate">{g.mech_class}</span>
                    <span className="font-mono shrink-0 ml-2">
                      {g.avg_tan.toFixed(3)} <span className="text-[10px] opacity-60">×{g.n}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="bg-white rounded-lg border border-gray-200 p-3" data-testid="versions-panel">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
              Platform versions
            </h2>
            <ul className="space-y-1">
              {versions.map((v) => {
                const isCurrent = v.platform_version === version;
                return (
                  <li
                    key={v.platform_version}
                    className={`text-[10px] font-mono px-2 py-1 rounded ${isCurrent ? 'bg-blue-50 text-blue-700 border border-blue-200' : 'text-gray-600'}`}
                  >
                    <div className="truncate">{v.platform_version}</div>
                    <div className="opacity-70">
                      {v.runs} runs · avg {v.avg_tan.toFixed(3)}
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>

          <section className="bg-white rounded-lg border border-gray-200 p-3" data-testid="plans-panel">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-600 mb-2">
              Recent plans
            </h2>
            {plans.length === 0 ? (
              <p className="text-xs text-gray-400 italic">No plans yet.</p>
            ) : (
              <ul className="space-y-1.5">
                {plans.map((p) => (
                  <li key={p.id} className="text-xs border border-gray-100 rounded p-2">
                    <div className="font-mono text-[10px] text-gray-500">{p.plan_id}</div>
                    <div className="text-gray-700 truncate" title={p.hypothesis}>
                      {p.target_class || 'all'} · {p.status}
                    </div>
                    {p.delta_score != null && (
                      <div className={`text-[10px] font-mono ${deltaColor(p.delta_score)}`}>
                        {deltaArrow(p.delta_score)} {p.delta_score.toFixed(3)}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* Center: canonical SummaryTable — same shape as CLI + /api/benchmark/summary */}
        <div className="lg:col-span-5 flex flex-col gap-3 overflow-hidden">
          <section className="bg-white rounded-lg border border-gray-200 flex flex-col flex-1 overflow-hidden" data-testid="summary-panel">
            <div className="px-3 py-2 border-b border-gray-200 flex items-center justify-between">
              <div className="flex items-center gap-1" data-testid="summary-kind-tabs">
                {(['runs', 'plans', 'sessions', 'versions'] as SummaryKind[]).map((k) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => setSummaryKind(k)}
                    className={`text-[10px] px-2 py-1 rounded ${
                      summaryKind === k
                        ? 'bg-blue-100 text-blue-700 font-semibold'
                        : 'text-gray-500 hover:bg-gray-100'
                    }`}
                    data-testid={`summary-kind-${k}`}
                  >
                    {k}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={refreshAll}
                className="text-[10px] text-gray-500 hover:text-gray-900"
                data-testid="refresh-btn"
              >
                Refresh
              </button>
            </div>
            <div className="flex-1 overflow-hidden">
              <SummaryTable
                data={summary}
                selectedShortId={selectedRunId != null ? `R${String(selectedRunId).padStart(4, '0')}` : null}
                onRowClick={(shortId) => {
                  // Decode short id back to numeric run id for the detail panel
                  if (shortId.startsWith('R')) {
                    const n = parseInt(shortId.slice(1), 10);
                    if (!Number.isNaN(n)) setSelectedRunId(n);
                  }
                }}
                emptyMessage={`No ${summaryKind} yet.`}
              />
            </div>
          </section>
        </div>

        {/* Right: selected run detail */}
        <div className="lg:col-span-4 flex flex-col gap-3 overflow-hidden">
          <section className="bg-white rounded-lg border border-gray-200 flex flex-col flex-1 overflow-hidden" data-testid="run-detail-panel">
            <div className="px-3 py-2 border-b border-gray-200">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-600">
                {selectedRunDetail
                  ? `${selectedRunDetail.run.reference_name} · run #${selectedRunDetail.run.id}`
                  : 'Run detail'}
              </h2>
              {selectedRunDetail && (
                <div className="text-[10px] text-gray-500 font-mono mt-0.5">
                  best {selectedRunDetail.run.best_tanimoto.toFixed(3)} ·
                  axes {selectedRunDetail.run.final_axes_passed}/5 ·
                  {selectedRunDetail.iterations.length} iters
                </div>
              )}
            </div>
            <div className="flex-1 overflow-y-auto p-2">
              {!selectedRunDetail ? (
                <p className="text-xs text-gray-400 italic p-2">Click a run to see iterations.</p>
              ) : (
                <ol className="space-y-1.5">
                  {selectedRunDetail.iterations.map((it) => (
                    <li
                      key={it.id}
                      className="text-xs border border-gray-100 rounded p-2 hover:border-blue-300 cursor-pointer"
                      data-testid={`iter-${it.iter_num}`}
                      onClick={() => {
                        if (it.smiles) {
                          setDossierFor({
                            smiles: it.smiles,
                            gene: selectedRunDetail.run.target_gene,
                          });
                        }
                      }}
                      title="Click to open the 7-axis acceptance dossier"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-[10px] text-gray-400">
                          #{it.iter_num} {it.move_kind}
                        </span>
                        <span className="font-mono">
                          {(it.tanimoto ?? 0).toFixed(3)}
                          {it.delta_tanimoto != null && (
                            <span className={`ml-1 text-[10px] ${deltaColor(it.delta_tanimoto)}`}>
                              {deltaArrow(it.delta_tanimoto)}{Math.abs(it.delta_tanimoto).toFixed(3)}
                            </span>
                          )}
                        </span>
                      </div>
                      {it.move_detail && (
                        <div className="text-[10px] text-gray-500 truncate" title={it.move_detail}>
                          {it.move_detail}
                        </div>
                      )}
                      {it.smiles && (
                        <div className="text-[10px] font-mono text-gray-400 truncate mt-0.5" title={it.smiles}>
                          {it.smiles}
                        </div>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </section>
        </div>
      </div>

      {/* 7-axis acceptance dossier modal — opens on iteration click */}
      {dossierFor && (
        <DossierModal
          smiles={dossierFor.smiles}
          targetGene={dossierFor.gene}
          onClose={() => setDossierFor(null)}
        />
      )}

      {/* Live driver panel — opens when a driver session is active */}
      <LiveDriverPanel
        sessionId={driverSession?.sessionId ?? null}
        streamUrl={driverSession?.streamUrl ?? null}
        onClose={() => {
          setDriverSession(null);
          refreshAll();
        }}
      />

      {/* Settings modal */}
      {showSettings && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="bench-settings-title"
          data-testid="settings-modal"
        >
          <div className="w-full max-w-md bg-white rounded-xl shadow-2xl overflow-hidden">
            <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
              <h2 id="bench-settings-title" className="text-base font-semibold text-gray-900">
                Suite settings
              </h2>
              <button
                type="button"
                onClick={() => setShowSettings(false)}
                aria-label="Close settings"
                className="text-gray-400 hover:text-gray-700"
              >
                ✕
              </button>
            </div>
            <div className="p-5 space-y-3">
              <label className="block text-xs">
                <span className="font-medium text-gray-700">Max iterations</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={maxIters}
                  onChange={(e) => setMaxIters(Number(e.target.value))}
                  className="mt-1 w-full border border-gray-200 rounded px-2 py-1.5 text-sm"
                  data-testid="settings-max-iters"
                />
              </label>
              <label className="block text-xs">
                <span className="font-medium text-gray-700">Mechanism class filter (optional)</span>
                <input
                  type="text"
                  value={classFilter}
                  onChange={(e) => setClassFilter(e.target.value)}
                  placeholder="e.g. covalent_kinase"
                  className="mt-1 w-full border border-gray-200 rounded px-2 py-1.5 text-sm font-mono"
                  data-testid="settings-class-filter"
                />
              </label>
              <div className="border-t border-gray-100 pt-3 mt-3">
                <p className="text-[10px] font-mono uppercase tracking-wider text-gray-400 mb-1.5">
                  Headless Claude driver
                </p>
                <label className="flex items-center gap-2 text-xs mb-2">
                  <input
                    type="checkbox"
                    checked={driverDryRun}
                    onChange={(e) => setDriverDryRun(e.target.checked)}
                    className="accent-blue-500"
                    data-testid="settings-dry-run"
                  />
                  <span>Dry-run (stub Claude — safe demo)</span>
                </label>
                <label className="block text-xs">
                  <span className="font-medium text-gray-700">Driver iterations</span>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={driverMaxIterations}
                    onChange={(e) => setDriverMaxIterations(Number(e.target.value))}
                    className="mt-1 w-full border border-gray-200 rounded px-2 py-1.5 text-sm"
                    data-testid="settings-driver-iters"
                  />
                </label>
              </div>
            </div>
            <div className="px-5 py-3 border-t border-gray-100 flex justify-end">
              <button
                type="button"
                onClick={() => setShowSettings(false)}
                className="text-xs px-4 py-2 rounded-md bg-blue-500 text-white hover:bg-blue-600"
                data-testid="settings-save"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
