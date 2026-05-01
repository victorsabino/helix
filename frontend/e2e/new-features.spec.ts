import { test, expect } from '@playwright/test';

const SCREENSHOT_DIR = './e2e/screenshots';
const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

async function snap(page: any, name: string) {
  await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
}

async function seedRun(page: any, molecules: any[] = []) {
  const runId = 'test-run-001';
  const run = {
    id: runId, jobId: JOB_ID, gene: 'COL5A1', variant: 'p.Gly874Glu',
    createdAt: new Date().toISOString(), status: 'completed', molecules,
  };
  await page.addInitScript((data: any) => {
    localStorage.setItem('helix_runs', JSON.stringify([data]));
    localStorage.setItem('helix_role', 'researcher');
  }, run);
  return runId;
}

async function fetchMolecules(page: any): Promise<any[]> {
  const resp = await page.request.get('http://localhost:8001/api/pipeline/');
  const jobs = await resp.json();
  const job = jobs.find((j: any) => j.id === JOB_ID);
  return job?.results || [];
}

// ─── SAR Tab ────────────────────────────────────────────────────────
test('SAR tab shows interactive spreadsheet', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);
  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  await page.getByText('SAR', { exact: true }).click();
  await page.waitForTimeout(1000);
  await snap(page, '30-sar-tab');

  // Should have a table with molecule data
  const body = await page.textContent('body');
  expect(body).toContain('Structure-Activity');
  expect(body).toContain('REINVENT4');
});

// ─── Synthesis Tab ──────────────────────────────────────────────────
test('synthesis tab loads and can analyze a molecule', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);
  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  await page.getByText('Synthesis', { exact: true }).click();
  await page.waitForTimeout(1000);
  await snap(page, '31-synthesis-tab');

  // Click first molecule to analyze
  const molBtn = page.locator('button').filter({ hasText: 'REINVENT4' }).first();
  if (await molBtn.count() > 0) {
    await molBtn.click();
    await page.waitForTimeout(5000); // wait for API
    await snap(page, '31-synthesis-results');
  }
});

// ─── Compare Page ───────────────────────────────────────────────────
test('compare page loads', async ({ page }) => {
  await page.goto('/compare');
  await page.waitForLoadState('networkidle');
  await snap(page, '32-compare-page');
});

// ─── All new tabs exist in analysis ─────────────────────────────────
test('analysis page has SAR and Synthesis tabs', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);
  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);
  await snap(page, '33-all-tabs');

  const body = await page.textContent('body');
  expect(body).toContain('SAR');
  expect(body).toContain('Synthesis');
  expect(body).toContain('Overview');
  expect(body).toContain('Candidates');
  expect(body).toContain('Structure');
  expect(body).toContain('Report');
});
