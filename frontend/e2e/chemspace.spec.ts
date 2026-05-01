import { test, expect } from '@playwright/test';

const SCREENSHOT_DIR = './e2e/screenshots';
const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

async function snap(page: any, name: string) {
  await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
}

test('chemical space tab shows scatter plot', async ({ page }) => {
  // Fetch molecules for seeding
  const resp = await page.request.get('http://localhost:8001/api/pipeline/');
  const jobs = await resp.json();
  const job = jobs.find((j: any) => j.id === JOB_ID);
  const molecules = job?.results || [];

  // Seed localStorage
  const run = {
    id: 'test-run-001', jobId: JOB_ID, gene: 'COL5A1', variant: 'p.Gly874Glu',
    createdAt: new Date().toISOString(), status: 'completed', molecules,
  };
  await page.addInitScript((data: any) => {
    localStorage.setItem('helix_runs', JSON.stringify([data]));
    localStorage.setItem('helix_role', 'researcher');
  }, run);

  await page.goto('/analysis/test-run-001');
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  // Click Chem Space tab
  await page.getByText('Chem Space', { exact: true }).click();
  await page.waitForTimeout(8000); // t-SNE computation takes a few seconds
  await snap(page, '40-chemspace-tab');

  const body = await page.textContent('body');
  expect(body).toContain('Chemical Space');
  expect(body).toContain('Color by');
});
