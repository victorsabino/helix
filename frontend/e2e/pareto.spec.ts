import { test, expect } from '@playwright/test';

const SCREENSHOT_DIR = './e2e/screenshots';
const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

async function snap(page: any, name: string) {
  await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
}

test('Pareto tab shows multi-objective scatter with Pareto front', async ({ page }) => {
  const resp = await page.request.get('http://localhost:8001/api/pipeline/');
  const jobs = await resp.json();
  const job = jobs.find((j: any) => j.id === JOB_ID);
  const molecules = job?.results || [];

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

  await page.getByText('Pareto', { exact: true }).click();
  await page.waitForTimeout(1000);
  await snap(page, '50-pareto-tab');

  const body = await page.textContent('body');
  expect(body).toContain('Multi-Objective');
  expect(body).toContain('Pareto');
});
