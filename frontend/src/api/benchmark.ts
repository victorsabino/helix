// Benchmark Lab API client. Mirrors backend/app/api/benchmark.py.
// Same JSON shape as the helix_bench CLI — UI and CLI are isomorphic.

const API = '/api/benchmark';

export interface BenchmarkRun {
  id: number;
  run_date: string;
  target_gene: string;
  target_variant: string | null;
  reference_name: string;
  platform_version: string;
  max_iterations: number;
  iterations_count: number;
  best_tanimoto: number;
  final_tanimoto: number;
  final_axes_passed: number;
  verdict_bucket: string;
  notes: string | null;
}

export interface BenchmarkIteration {
  id: number;
  run_id: number;
  iter_num: number;
  move_kind: string;
  move_detail: string | null;
  smiles: string;
  tanimoto: number | null;
  delta_tanimoto: number | null;
  has_warhead: number | null;
  mw: number | null;
  qed: number | null;
  axes_passed: number | null;
  notes: string | null;
}

export interface BenchmarkGap {
  mech_class: string;
  n: number;
  avg_tan: number;
  min_tan: number;
  max_tan: number;
  avg_axes: number;
}

export interface PlatformVersion {
  platform_version: string;
  runs: number;
  avg_tan: number;
  avg_axes: number;
  first_seen: string;
  last_seen: string;
}

export interface BenchmarkPlan {
  id: number;
  plan_id: string;
  created_at: string;
  source: string;
  target_class: string | null;
  baseline_score: number | null;
  hypothesis: string;
  status: string;
  delta_score: number | null;
  kept: number | null;
}

export interface BenchmarkSession {
  id: number;
  session_id: string;
  started_at: string;
  ended_at: string | null;
  status: string;
  iterations: number;
  baseline_score: number | null;
  best_score: number | null;
}

export interface DiffRow {
  drug: string;
  from_tan: number;
  to_tan: number;
  delta: number;
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API}${path}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// Canonical glance shape — same columns+rows contract the CLI + HTML use.
// See backend/app/api/benchmark.py _SUMMARY_VIEWS for the column specs.
export interface SummaryColumn {
  key: string;
  label: string;
  align: 'left' | 'right' | 'center';
  width?: number;
}

export interface SummaryResponse {
  kind: string;
  columns: SummaryColumn[];
  rows: Record<string, string | number | null>[];
  count: number;
  returned: number;
}

export type SummaryKind = 'runs' | 'plans' | 'sessions' | 'versions';

export async function fetchSummary(
  kind: SummaryKind,
  limit = 50,
): Promise<SummaryResponse> {
  return getJson<SummaryResponse>(`/summary?kind=${kind}&limit=${limit}`);
}

export interface DetailResponse {
  short_id: string;
  kind: string;
  row: Record<string, unknown>;
  children?: Record<string, unknown[]>;
}

export async function fetchDetail(shortId: string): Promise<DetailResponse> {
  return getJson<DetailResponse>(`/detail/${shortId}`);
}

export async function fetchVersion() {
  return getJson<{ version: string; snapshot: unknown }>('/version');
}

export async function fetchRuns(limit = 50) {
  return getJson<{ runs: BenchmarkRun[]; count: number }>(`/runs?limit=${limit}`);
}

export async function fetchRun(id: number) {
  return getJson<{ run: BenchmarkRun; iterations: BenchmarkIteration[] }>(
    `/runs/${id}`,
  );
}

export async function fetchGaps() {
  return getJson<{ version: string | null; gaps: BenchmarkGap[] }>('/gaps');
}

export async function fetchVersions() {
  return getJson<{ versions: PlatformVersion[] }>('/versions');
}

export async function fetchDiff(fromV: string, toV: string) {
  return getJson<{ from_version: string; to_version: string; rows: DiffRow[] }>(
    `/diff?from_v=${encodeURIComponent(fromV)}&to_v=${encodeURIComponent(toV)}`,
  );
}

export async function fetchPlans(limit = 20) {
  return getJson<{ plans: BenchmarkPlan[] }>(`/plans?limit=${limit}`);
}

export async function fetchSessions(limit = 20) {
  return getJson<{ sessions: BenchmarkSession[] }>(`/sessions?limit=${limit}`);
}

export async function generatePlan() {
  const res = await fetch(`${API}/plan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({}),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json() as Promise<{
    plan_id: string;
    target_class: string;
    baseline_score: number;
    hypothesis: string;
    status: string;
  }>;
}

export async function runSuite(maxIters = 6, mechClass?: string) {
  const res = await fetch(`${API}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ max_iters: maxIters, mech_class: mechClass ?? null }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json() as Promise<{
    new_run_count: number;
    new_runs: { id: number; reference_name: string; best_tanimoto: number; final_axes_passed: number }[];
    stdout_tail: string;
  }>;
}

export interface DriverRunResponse {
  session_id: string;
  pid: number;
  plan_id: string;
  dry_run: boolean;
  max_iterations: number;
  journal: string;
  stream_url: string;
}

export interface AcceptanceAxis {
  name: string;
  passed: boolean | null;          // null = skipped (placeholder, not measured)
  value: number | string | null;
  threshold: number | string | null;
  detail: string;
}

export interface AcceptanceReport {
  smiles: string;
  canonical_smiles: string;
  target_gene: string | null;
  valid: boolean;
  error: string;
  axes: AcceptanceAxis[];
  axes_passed: number;
  axes_total: number;
  overall_pass: boolean;
  properties: Record<string, number>;
}

export interface DossierResponse {
  report: AcceptanceReport;
  chemistry_facts: {
    scaffold_class: string;
    ring_systems: string[];
    functional_groups: string[];
    formula: string;
    mw: number;
    qed: number;
  };
  platform_version: string;
}

export async function fetchDossier(
  smiles: string,
  targetGene?: string,
): Promise<DossierResponse> {
  const res = await fetch(`${API}/dossier`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ smiles, target_gene: targetGene ?? null }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function spawnDriverRun(args: {
  plan_id: string;
  dry_run?: boolean;
  max_iterations?: number;
}): Promise<DriverRunResponse> {
  const res = await fetch(`${API}/driver/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      plan_id: args.plan_id,
      dry_run: args.dry_run ?? false,
      max_iterations: args.max_iterations ?? 1,
    }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}
