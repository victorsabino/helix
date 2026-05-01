import { type Page } from '@playwright/test';

export const API = 'http://localhost:8001';
export const APP = 'http://localhost:5173';
export const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';
export const SCREENSHOTS = './screenshots';

/** Take a named screenshot */
export async function snap(page: Page, name: string) {
  await page.screenshot({ path: `${SCREENSHOTS}/${name}.png`, fullPage: true });
}

/** Fetch molecules from the pipeline API */
export async function fetchMolecules(page: Page): Promise<any[]> {
  const resp = await page.request.get(`${API}/api/pipeline/`);
  const jobs = await resp.json();
  const job = jobs.find((j: any) => j.id === JOB_ID);
  return job?.results || [];
}

/** Seed localStorage with a run pointing to real backend data */
export async function seedRun(page: Page, molecules: any[] = []) {
  const runId = 'test-run-001';
  const run = {
    id: runId,
    jobId: JOB_ID,
    gene: 'COL5A1',
    variant: 'p.Gly874Glu',
    createdAt: new Date().toISOString(),
    status: 'completed',
    molecules,
  };
  await page.addInitScript((data: any) => {
    localStorage.setItem('helix_runs', JSON.stringify([data]));
    localStorage.setItem('helix_role', 'researcher');
  }, run);
  return runId;
}

/** Wait for network idle + extra ms */
export async function waitFor(page: Page, ms = 1000) {
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(ms);
}

/** Collect console errors from a page visit */
export async function collectErrors(page: Page): Promise<string[]> {
  const errors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(msg.text());
  });
  page.on('response', resp => {
    if (resp.status() >= 400 && resp.status() !== 404) {
      errors.push(`HTTP ${resp.status()}: ${resp.url()}`);
    }
  });
  return errors;
}
