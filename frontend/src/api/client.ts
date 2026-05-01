import type { SSEEvent } from '../types';
import { toast } from '../components/ui/Toast';

// ─── Shared fetch wrapper ─────────────────────────────────────────────────────

type ApiFetchOptions = RequestInit & {
  silent?: boolean;
  retries?: number;
  retryBaseMs?: number;
};

class HttpError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = 'HttpError';
  }
}

const DEFAULT_RETRIES = 3;
const DEFAULT_BASE_MS = 250;

// Only these methods are safe to retry by default (idempotent by spec).
// POST/PUT/PATCH/DELETE can still opt-in via `retries > 0` explicitly — but by
// default they are NOT retried because retrying a partially-succeeded POST
// would duplicate rows, spawn duplicate background jobs, etc. See backend
// audit in Phase A.1 review.
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

function abortableSleep(ms: number, signal?: AbortSignal | null): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function jitter(delay: number): number {
  // Full jitter (AWS backoff blog): random in [delay/2, delay). Prevents
  // page-load fanout from retrying in lockstep.
  return delay * (0.5 + Math.random() * 0.5);
}

function isRetriableStatus(status: number): boolean {
  // 5xx (server error), 408 (timeout), 429 (rate limit).
  return status >= 500 || status === 408 || status === 429;
}

function isNetworkError(err: unknown): boolean {
  if (!(err instanceof Error)) return false;
  if (err.name === 'AbortError') return false;
  // TypeError from fetch on DNS/offline/CORS; also known message fragments.
  if (err.name === 'TypeError') return true;
  const msg = err.message.toLowerCase();
  return (
    msg.includes('network') ||
    msg.includes('failed to fetch') ||
    msg.includes('load failed')
  );
}

async function apiFetch<T>(url: string, options?: ApiFetchOptions): Promise<T> {
  const silent = options?.silent;
  const signal = options?.signal;

  // Retries default to 3 for safe methods, 0 for mutations. Callers can
  // override by passing `retries` explicitly (e.g., idempotent POSTs).
  const method = (options?.method ?? 'GET').toUpperCase();
  const defaultRetries = SAFE_METHODS.has(method) ? DEFAULT_RETRIES : 0;
  const retries = options?.retries ?? defaultRetries;
  const baseMs = options?.retryBaseMs ?? DEFAULT_BASE_MS;

  let attempt = 0;

  // Loop always exits via return or throw. `attempt` counts completed attempts.
  // Maximum total attempts = retries + 1 (initial try + retries).
  while (true) {
    if (signal?.aborted) {
      throw new DOMException('Aborted', 'AbortError');
    }
    try {
      const res = await fetch(url, options);
      if (!res.ok) {
        const errBody = await res
          .json()
          .catch(() => ({ detail: res.statusText }));
        const message =
          (errBody as { detail?: string }).detail || `API error: ${res.status}`;
        const httpErr = new HttpError(res.status, message);
        if (isRetriableStatus(res.status) && attempt < retries) {
          const delay = jitter(baseMs * Math.pow(2, attempt));
          await abortableSleep(delay, signal);
          attempt += 1;
          continue;
        }
        if (!silent) toast(message, 'error');
        throw httpErr;
      }
      // 204 No Content (defensive — no current backend endpoint returns it).
      if (res.status === 204) return undefined as T;
      return (await res.json()) as T;
    } catch (err) {
      // Never retry aborts; never toast them.
      if (err instanceof Error && err.name === 'AbortError') {
        throw err;
      }
      // HttpError was already toasted+thrown above if non-retriable or exhausted.
      if (err instanceof HttpError) throw err;
      // Network error path.
      if (isNetworkError(err) && attempt < retries) {
        const delay = jitter(baseMs * Math.pow(2, attempt));
        await abortableSleep(delay, signal);
        attempt += 1;
        continue;
      }
      if (!silent) {
        const message = err instanceof Error ? err.message : String(err);
        toast(message, 'error');
      }
      throw err;
    }
  }
}

export { HttpError };

// ─── Patient Management API ───────────────────────────────────────────────────

export interface Patient {
  id: number;
  name: string;
  dob?: string;
  mrn?: string;
  notes?: string;
}

export interface Variant {
  id: number;
  gene: string;
  variant: string;
  phenotype?: string;
  source?: string;
  confirmed?: boolean;
}

export interface Medication {
  id: number;
  drug_name: string;
  dose?: string;
  frequency?: string;
  status?: string;
}

export interface Alert {
  id: number;
  severity: 'critical' | 'warning' | 'info';
  gene?: string;
  drug?: string;
  message: string;
  recommendation?: string;
  resolved?: boolean;
  cpic_level?: string;
}

export interface Document {
  id: number;
  filename: string;
  original_name: string;
  doc_type?: string;
  created_at?: string;
}

export interface Condition {
  id: string;
  patient_id: string;
  name: string;
  normalized_name: string;
  disease_db_id: number | null;
  source: 'manual' | 'chat' | 'document';
  confirmed: number;
  notes: string;
  created_at: string;
}

export interface PatientProfile extends Patient {
  variants: Variant[];
  medications: Medication[];
  alerts: Alert[];
  documents?: Document[];
  conditions?: Condition[];
}

const API_BASE = '/api';

export async function listPatients(): Promise<{ patients: Patient[] }> {
  return apiFetch(`${API_BASE}/patients/`);
}

export async function createPatient(data: { name: string; dob?: string; mrn?: string; notes?: string }): Promise<Patient> {
  return apiFetch(`${API_BASE}/patients/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function getPatient(id: string | number): Promise<PatientProfile> {
  return apiFetch(`${API_BASE}/patients/${id}`);
}

export async function updatePatient(id: string | number, data: Partial<Patient>): Promise<Patient> {
  return apiFetch(`${API_BASE}/patients/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function addVariant(patientId: string | number, data: { gene: string; variant: string; phenotype?: string }): Promise<Variant> {
  return apiFetch(`${API_BASE}/patients/${patientId}/variants`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function confirmVariant(patientId: string | number, variantId: string | number): Promise<Variant> {
  return apiFetch(`${API_BASE}/patients/${patientId}/variants/${variantId}/confirm`, { method: 'PUT' });
}

export async function addMedication(patientId: string | number, data: { drug_name: string; dose?: string; frequency?: string }): Promise<Medication> {
  return apiFetch(`${API_BASE}/patients/${patientId}/medications`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function updateMedication(patientId: string | number, medicationId: string | number, data: Partial<Medication>): Promise<Medication> {
  return apiFetch(`${API_BASE}/patients/${patientId}/medications/${medicationId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

// ─── Conditions (diseases / syndromes) ────────────────────────────────────────

export async function listConditions(patientId: string | number): Promise<Condition[]> {
  return apiFetch(`${API_BASE}/patients/${patientId}/conditions`, { silent: true });
}

export async function addCondition(patientId: string | number, data: { name: string; notes?: string }): Promise<Condition> {
  return apiFetch(`${API_BASE}/patients/${patientId}/conditions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function confirmCondition(patientId: string | number, conditionId: string): Promise<Condition> {
  return apiFetch(`${API_BASE}/patients/${patientId}/conditions/${conditionId}/confirm`, { method: 'PUT' });
}

export async function deleteCondition(patientId: string | number, conditionId: string): Promise<void> {
  return apiFetch(`${API_BASE}/patients/${patientId}/conditions/${conditionId}`, { method: 'DELETE' });
}

export async function uploadDocument(patientId: string | number, file: File): Promise<Document> {
  const form = new FormData();
  form.append('file', file);
  return apiFetch(`${API_BASE}/patients/${patientId}/documents`, { method: 'POST', body: form });
}

export async function listDocuments(patientId: string | number): Promise<Document[]> {
  return apiFetch(`${API_BASE}/patients/${patientId}/documents`);
}

export async function parseDocument(patientId: string | number, documentId: string | number): Promise<{ proposed_variants: Variant[] }> {
  return apiFetch(`${API_BASE}/patients/${patientId}/documents/${documentId}/parse`, { method: 'POST' });
}

export async function checkInteractions(patientId: string | number): Promise<{ alerts: Alert[] }> {
  return apiFetch(`${API_BASE}/patients/${patientId}/check`, { method: 'POST' });
}

export async function getAlerts(patientId: string | number): Promise<Alert[]> {
  return apiFetch(`${API_BASE}/patients/${patientId}/alerts`);
}

export async function listPipelineJobs(): Promise<any[]> {
  return apiFetch<any[]>(`${API_BASE}/pipeline/`);
}

export async function chatGenes(): Promise<{ genes: string[] }> {
  return apiFetch(`${API_BASE}/chat/genes`);
}

export async function chatDrugs(): Promise<{ drugs: string[] }> {
  return apiFetch(`${API_BASE}/chat/drugs`);
}

export async function startPipeline(gene: string, variant: string): Promise<{ job_id: string }> {
  return apiFetch(`${API_BASE}/pipeline/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ gene, variant }),
  });
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function getPipelineStatus(jobId: string): Promise<any> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return apiFetch<any>(`${API_BASE}/pipeline/${jobId}`);
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function getVariants(jobId: string): Promise<any> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return apiFetch<any>(`${API_BASE}/variants/${jobId}`, { silent: true });
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function getMolecules(jobId: string): Promise<any> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return apiFetch<any>(`${API_BASE}/molecules/${jobId}`);
}

export function getProteinPdbUrl(jobId: string): string {
  return `${API_BASE}/proteins/${jobId}/pdb`;
}

export async function optimizeJob(jobId: string) {
  const res = await fetch(`${API_BASE}/optimize/${jobId}/optimize`, { method: 'POST' });
  if (!res.ok) throw new Error(`Failed to trigger optimization: ${res.statusText}`);
  return res.json();
}

// ─── Chat V2 API ──────────────────────────────────────────────────────────────

export async function chatV2(data: {
  message: string;
  conversation_id?: string;
  patient_id?: string;
  action?: unknown;
}): Promise<{ conversation_id: string; blocks: unknown[] }> {
  return apiFetch(`${API_BASE}/chat/v2`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function chatUpload(
  file: File,
  conversationId: string,
  patientId?: string,
): Promise<{ conversation_id: string; blocks: unknown[] }> {
  const form = new FormData();
  form.append('file', file);
  form.append('conversation_id', conversationId);
  if (patientId) form.append('patient_id', patientId);
  return apiFetch(`${API_BASE}/chat/v2/upload`, { method: 'POST', body: form });
}

export function chatV2Stream(
  data: { message: string; conversation_id?: string; patient_id?: string; action?: unknown },
  onBlock: (block: Record<string, unknown>) => void,
  onDone: () => void,
  onError: (err: Error) => void,
): AbortController {
  const controller = new AbortController();

  fetch(`${API_BASE}/chat/v2/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
    signal: controller.signal,
  })
    .then(async (res) => {
      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const parsed = JSON.parse(line.slice(6)) as Record<string, unknown>;
              if (parsed.type === 'done') {
                onDone();
              } else if (parsed.type !== 'meta') {
                onBlock(parsed);
              }
            } catch {
              // ignore malformed lines
            }
          }
        }
      }
      onDone();
    })
    .catch((err: unknown) => {
      if ((err as { name?: string }).name !== 'AbortError') {
        onError(err instanceof Error ? err : new Error(String(err)));
      }
    });

  return controller;
}

// v3: LLM-first streaming
export function chatV3Stream(
  data: { message: string; conversation_id?: string; patient_id?: string },
  onBlock: (block: Record<string, unknown>) => void,
  onDone: () => void,
  onError: (err: Error) => void,
): AbortController {
  const controller = new AbortController();
  fetch(`${API_BASE}/chat/v3/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
    signal: controller.signal,
  })
    .then(async (res) => {
      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const parsed = JSON.parse(line.slice(6)) as Record<string, unknown>;
              if (parsed.type === 'done') { onDone(); }
              else if (parsed.type !== 'meta') { onBlock(parsed); }
            } catch { /* skip */ }
          }
        }
      }
      onDone();
    })
    .catch((err: unknown) => {
      if ((err as { name?: string }).name !== 'AbortError') {
        onError(err instanceof Error ? err : new Error(String(err)));
      }
    });
  return controller;
}

export async function globalSearch(q: string): Promise<{
  patients: Array<{ id: number; name: string; mrn?: string }>;
  genes: string[];
  drugs: string[];
}> {
  return apiFetch(`${API_BASE}/search?q=${encodeURIComponent(q)}`);
}

export async function chatAutocomplete(q: string): Promise<{
  genes: string[];
  drugs: string[];
  skills: { command: string; description: string }[];
}> {
  const res = await fetch(`${API_BASE}/chat/v2/autocomplete?q=${encodeURIComponent(q)}`);
  return res.json();
}

export async function chatSkills(): Promise<{ skills: unknown[] }> {
  const res = await fetch(`${API_BASE}/chat/v2/skills`);
  return res.json();
}

// ─── Projects API ────────────────────────────────────────────────────────────

export interface ProjectSummary {
  id: number;
  name: string;
  gene?: string;
  variant?: string;
  status: 'active' | 'completed' | 'archived';
  molecule_count: number;
  entry_count: number;
  patient_count: number;
  description?: string;
  created_at?: string;
  updated_at?: string;
}

export interface ProjectMolecule {
  id: number;
  smiles?: string;
  name?: string;
  binding_score?: number;
  qed?: number;
  status: string;
  decision_reason?: string;
  mechanism_hypothesis?: string;
  created_at?: string;
}

export interface NotebookEntry {
  id: number;
  title: string;
  content?: string;
  entry_type: 'note' | 'decision' | 'result' | 'milestone';
  outcome?: 'positive' | 'negative';
  created_at?: string;
}

export interface ProjectPatient {
  id: number;
  name: string;
  mrn?: string;
  variant?: string;
  medication?: string;
  project_count?: number;
}

export interface ProjectReference {
  id: number;
  ref_type: 'pubmed' | 'clinicaltrial' | 'url';
  ref_id?: string;
  title?: string;
  url?: string;
  notes?: string;
  created_at?: string;
}

export interface ProjectFile {
  id: number;
  filename: string;
  original_name: string;
  created_at?: string;
}

export interface ProjectDetail extends ProjectSummary {
  molecules: ProjectMolecule[];
  entries: NotebookEntry[];
  patients: ProjectPatient[];
  files: ProjectFile[];
  references: ProjectReference[];
}

export async function createProject(data: { name: string; gene?: string; variant?: string; description?: string }): Promise<ProjectDetail> {
  return apiFetch(`${API_BASE}/projects/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function listProjects(): Promise<ProjectSummary[]> {
  return apiFetch(`${API_BASE}/projects/`);
}

export async function getProject(id: string): Promise<ProjectDetail> {
  return apiFetch(`${API_BASE}/projects/${id}`);
}

export async function updateProject(id: string, data: Partial<ProjectSummary>): Promise<ProjectDetail> {
  return apiFetch(`${API_BASE}/projects/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function addNotebookEntry(projectId: string, data: { title: string; content?: string; entry_type: string }): Promise<NotebookEntry> {
  return apiFetch(`${API_BASE}/projects/${projectId}/notebook`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function saveProjectMolecule(projectId: string, data: Partial<ProjectMolecule>): Promise<ProjectMolecule> {
  return apiFetch(`${API_BASE}/projects/${projectId}/molecules`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function updateProjectMolecule(projectId: string, molId: string, data: Partial<ProjectMolecule>): Promise<ProjectMolecule> {
  return apiFetch(`${API_BASE}/projects/${projectId}/molecules/${molId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export async function linkProjectPatient(projectId: string, patientId: string): Promise<void> {
  return apiFetch(`${API_BASE}/projects/${projectId}/patients/${patientId}`, { method: 'POST' });
}

export async function addProjectReference(projectId: string, data: { ref_type: string; ref_id?: string; title?: string; url?: string; notes?: string }): Promise<ProjectReference> {
  return apiFetch(`${API_BASE}/projects/${projectId}/references`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

// ─── Research APIs ────────────────────────────────────────────────────────────

export interface Paper {
  pmid: string;
  title: string;
  authors: string[];
  journal: string;
  date: string;
  url: string;
}

export interface Trial {
  nct_id: string;
  title: string;
  status: string;
  phase?: string;
  summary?: string;
  url: string;
}

export interface ClinVarVariant {
  variant_id?: string;
  name?: string;
  significance?: string;
  condition?: string;
}

export interface CPICDrug {
  drug?: string;
  level?: string;
  recommendation?: string;
  [key: string]: unknown;
}

export interface TargetInfo {
  gene: string;
  uniprot?: string;
  clinvar_variants?: ClinVarVariant[];
  cpic_drugs?: CPICDrug[];
  structure?: string;
  literature_count?: number;
  trials_count?: number;
}

export async function searchLiterature(q: string): Promise<{ papers: Paper[] }> {
  return apiFetch(`${API_BASE}/literature/search?q=${encodeURIComponent(q)}`);
}

export async function searchTrials(q: string): Promise<{ studies: Trial[] }> {
  return apiFetch(`${API_BASE}/trials/search?q=${encodeURIComponent(q)}`);
}

export async function getTarget(gene: string): Promise<TargetInfo> {
  return apiFetch(`${API_BASE}/targets/${encodeURIComponent(gene)}`);
}

export function getMolSvgUrl(smiles: string, width = 250, height = 250): string {
  return `${API_BASE}/mol/svg?smiles=${encodeURIComponent(smiles)}&width=${width}&height=${height}`;
}

export interface SimilarMolecule {
  id?: number;
  name?: string;
  smiles: string;
  similarity: number;
  project_name?: string;
  project_id?: string;
  status?: string;
  binding_score?: number;
  qed?: number;
}

export interface SimilaritySearchResult {
  results: SimilarMolecule[];
  query_smiles: string;
  threshold: number;
  total_searched: number;
  error?: string;
}

export interface SimilarityMatrixResult {
  names: string[];
  matrix: number[][];
  error?: string;
}

export async function findSimilarMolecules(
  smiles: string,
  threshold = 0.7,
  limit = 20,
): Promise<SimilaritySearchResult> {
  return apiFetch(
    `${API_BASE}/mol/similar?smiles=${encodeURIComponent(smiles)}&threshold=${threshold}&limit=${limit}`,
  );
}

export async function getSimilarityMatrix(projectId: string, maxMols = 20): Promise<SimilarityMatrixResult> {
  return apiFetch(`${API_BASE}/mol/similarity-matrix?project_id=${encodeURIComponent(projectId)}&max_mols=${maxMols}`);
}

export function subscribeToPipeline(jobId: string, onEvent: (event: SSEEvent) => void): EventSource {
  const es = new EventSource(`${API_BASE}/events/${jobId}`);
  es.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      onEvent(data);
    } catch {}
  };
  return es;
}
