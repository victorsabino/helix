// Designer-specific API calls (separate from main client.ts)

const API_BASE = '/api';

export interface ConditionDefaults {
  brief?: string;
  avoid: string[];
  prefer: string[];
}

/** Look up suggested avoid/prefer constraints for a condition. */
export async function fetchConditionDefaults(condition: string): Promise<ConditionDefaults> {
  try {
    const resp = await fetch(`${API_BASE}/designer/condition-defaults`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ condition }),
    });
    if (!resp.ok) return { avoid: [], prefer: [] };
    return await resp.json();
  } catch {
    return { avoid: [], prefer: [] };
  }
}

export interface DrugStarter {
  id: number;
  name: string;
  smiles: string;
  indication: string;
  target_class: string;
  targets: string[];
  properties: {
    mw: number;
    logp: number;
    hbd: number;
    hba: number;
    qed: number;
  };
  oral: boolean;
  tags: string[];
  notes: string;
  score: number;
  reasons: string[];
}

export interface StarterQuery {
  condition?: string;
  targets?: string[];
  effects?: string[];
  avoid?: string[];
  prefer?: string[];
  limit?: number;
}

export interface PlanStep {
  id: string;
  action: 'generate' | 'modify' | 'score' | 'dock' | 'admet' | 'iterate' | 'explain';
  description: string;
}

export interface PlanResponse {
  steps: PlanStep[];
  actions?: Record<string, string>;
  error?: string;
}

export interface ReviewFinding {
  severity: 'high' | 'medium' | 'low';
  text: string;
}

export interface ReviewReport {
  reviewer: 'pharma' | 'safety' | 'synthesis' | 'novelty';
  score: number;
  findings: ReviewFinding[];
  recommendation: string;
  properties?: Record<string, number>;
  sa_score?: number | null;
  nearest?: { name: string; similarity: number }[];
}

export interface ReviewResponse {
  reports: ReviewReport[];
  available?: string[];
  error?: string;
}

export interface JobInfo {
  id: string;
  kind: string;
  status: 'pending' | 'running' | 'done' | 'error' | 'cancelled';
  progress: number;
  message: string;
  result?: unknown;
  error?: string | null;
  created_at: number;
  started_at?: number | null;
  finished_at?: number | null;
}

export async function createDesignerJob(args: {
  kind: string;
  smiles?: string;
  n?: number;
}): Promise<{ job?: JobInfo; error?: string }> {
  try {
    const resp = await fetch(`${API_BASE}/designer/jobs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    });
    if (!resp.ok) return { error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    return { error: String(e) };
  }
}

export async function listDesignerJobs(
  signal?: AbortSignal,
): Promise<{ jobs: JobInfo[] }> {
  try {
    const resp = await fetch(`${API_BASE}/designer/jobs`, { signal });
    if (!resp.ok) return { jobs: [] };
    return await resp.json();
  } catch {
    return { jobs: [] };
  }
}

export async function cancelDesignerJob(id: string): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE}/designer/jobs/${id}/cancel`, {
      method: 'POST',
    });
    if (!resp.ok) return false;
    const data = await resp.json();
    return Boolean(data.cancelled);
  } catch {
    return false;
  }
}

export interface StructureInfo {
  available: boolean;
  uid?: string;
  source?: string;
  binding_site?: { label: string; center: number[]; size: number[] } | null;
  path?: string;
  error?: string;
}

/** Ensure a PDB exists for a target — fetches from AlphaFold/PDB if needed. */
export async function ensureTargetStructure(
  gene: string,
): Promise<StructureInfo> {
  try {
    const resp = await fetch(`${API_BASE}/designer/structure`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gene }),
    });
    if (!resp.ok) return { available: false, error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    return { available: false, error: String(e) };
  }
}

export interface ChemistryFacts {
  smiles: string;
  canonical_smiles: string;
  formula: string;
  mw: number;
  logp: number;
  hbd: number;
  hba: number;
  tpsa: number;
  qed: number;
  rotatable: number;
  ring_count: number;
  aromatic_rings: number;
  lipinski_pass: boolean;
  ring_systems: string[];
  functional_groups: string[];
  scaffold_class: string;
  murcko_smiles: string;
  valid: boolean;
  error: string;
}

/** Compute deterministic RDKit chemistry facts for a SMILES. */
export async function fetchChemistryFacts(
  smiles: string,
  signal?: AbortSignal,
): Promise<{ facts: ChemistryFacts | null; error?: string }> {
  try {
    const resp = await fetch(`${API_BASE}/designer/facts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ smiles }),
      signal,
    });
    if (!resp.ok) return { facts: null, error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    if ((e as { name?: string }).name === 'AbortError') throw e;
    return { facts: null, error: String(e) };
  }
}

export interface DiffResponse {
  svg_a?: string;
  svg_b?: string;
  shared_atoms?: number;
  removed_atoms?: number;
  added_atoms?: number;
  mcs_smarts?: string;
  error?: string;
}

/** Compute a two-molecule atom-level diff rendered as SVG. */
export async function fetchMolDiff(args: {
  smiles_a: string;
  smiles_b: string;
  width?: number;
  height?: number;
}): Promise<DiffResponse> {
  try {
    const resp = await fetch(`${API_BASE}/designer/diff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ width: 400, height: 280, ...args }),
    });
    if (!resp.ok) return { error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    return { error: String(e) };
  }
}

/** Run one or more specialized reviewer subagents on a molecule. */
export async function fetchDesignerReview(args: {
  smiles: string;
  reviewers?: string[];
  goal?: unknown;
}): Promise<ReviewResponse> {
  try {
    const resp = await fetch(`${API_BASE}/designer/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    });
    if (!resp.ok) return { reports: [], error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    return { reports: [], error: String(e) };
  }
}

/** Ask the backend to propose a multi-step plan for the user's request. */
export async function fetchDesignerPlan(args: {
  message: string;
  smiles?: string;
  goal?: unknown;
}): Promise<PlanResponse> {
  try {
    const resp = await fetch(`${API_BASE}/designer/plan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ smiles: '', ...args }),
    });
    if (!resp.ok) return { steps: [], error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (e) {
    return { steps: [], error: String(e) };
  }
}

/** Get FDA drug starting points ranked for the current design goal. */
export async function fetchDrugStarters(
  query: StarterQuery,
  signal?: AbortSignal,
): Promise<{ starters: DrugStarter[]; total: number; error?: string }> {
  try {
    const resp = await fetch(`${API_BASE}/designer/starters`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ limit: 5, ...query }),
      signal,
    });
    if (!resp.ok) return { starters: [], total: 0, error: `HTTP ${resp.status}` };
    return await resp.json();
  } catch (err) {
    if ((err as { name?: string }).name === 'AbortError') throw err;
    return { starters: [], total: 0, error: String(err) };
  }
}
