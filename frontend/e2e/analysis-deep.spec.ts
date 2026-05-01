import { test, expect } from '@playwright/test';

const SCREENSHOT_DIR = './e2e/screenshots';
const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

async function snap(page: any, name: string) {
  await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
}

// Seed localStorage with a run that maps to the real backend job
async function seedRun(page: any, molecules: any[] = []) {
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

// Fetch molecule data from the pipeline API for seeding
async function fetchMolecules(page: any): Promise<any[]> {
  const resp = await page.request.get(`http://localhost:8001/api/pipeline/`);
  const jobs = await resp.json();
  const job = jobs.find((j: any) => j.id === JOB_ID);
  return job?.results || [];
}

// ─── Analysis page with seeded data ─────────────────────────────────
test('analysis page loads with seeded run data', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);

  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(2000);
  await snap(page, '20-analysis-loaded');

  const body = await page.textContent('body');
  expect(body).toContain('COL5A1');
  expect(body).toContain('p.Gly874Glu');
});

// ─── Overview tab ───────────────────────────────────────────────────
test('overview tab shows variant + molecule summary', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);

  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(2000);
  await snap(page, '21-overview-tab');
});

// ─── Candidates tab ─────────────────────────────────────────────────
test('candidates tab shows ranked molecules', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);

  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  await page.getByText('Candidates', { exact: true }).click();
  await page.waitForTimeout(1000);
  await snap(page, '22-candidates-tab');
});

// ─── Structure tab (protein viewer) ─────────────────────────────────
test('structure tab renders protein viewer', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);

  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  await page.getByText('Structure', { exact: true }).click();
  await page.waitForTimeout(3000); // NGL needs time to load
  await snap(page, '23-structure-tab');
});

// ─── Report tab ─────────────────────────────────────────────────────
test('report tab renders therapeutic candidate report', async ({ page }) => {
  const molecules = await fetchMolecules(page);
  const runId = await seedRun(page, molecules);

  await page.goto(`/analysis/${runId}`);
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  await page.getByText('Report', { exact: true }).click();
  await page.waitForTimeout(1000);
  await snap(page, '24-report-tab');

  const body = await page.textContent('body');
  expect(body).toContain('Therapeutic Candidate Report');
  expect(body).toContain('COL5A1');
  expect(body).toContain('Methodology');
});

// ─── Chat discovery flow ────────────────────────────────────────────
test('chat shows tool calls and structured responses', async ({ page }) => {
  await page.goto('/chat');
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  const input = page.locator('textarea, input[type="text"]').first();
  await input.fill('COL5A1 p.Gly874Glu');
  await snap(page, '25-chat-typed');

  await input.press('Enter');
  // Wait for tool calls to appear
  await page.waitForTimeout(8000);
  await snap(page, '25-chat-response');

  // Wait longer for full synthesis
  await page.waitForTimeout(10000);
  await snap(page, '25-chat-complete');
});
