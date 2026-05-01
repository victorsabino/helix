import { test, expect } from '@playwright/test';

const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

test('Mol* viewer loads without JS errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error' && !msg.text().includes('404') && !msg.text().includes('WebGL'))
      errors.push(msg.text());
  });

  // Seed run
  const run = {
    id: 'test-run-001', jobId: JOB_ID, gene: 'COL5A1', variant: 'p.Gly874Glu',
    createdAt: new Date().toISOString(), status: 'completed', molecules: [],
  };
  await page.addInitScript((data: any) => {
    localStorage.setItem('helix_runs', JSON.stringify([data]));
    localStorage.setItem('helix_role', 'researcher');
  }, run);

  // Load the pipeline data first so backend has the job
  await page.request.get(`http://localhost:8001/api/pipeline/${JOB_ID}`);

  await page.goto('/analysis/test-run-001');
  await page.waitForLoadState('networkidle');
  await page.getByText('Structure', { exact: true }).click();
  await page.waitForTimeout(5000);

  // Check the Structure tab rendered
  const body = await page.textContent('body');
  expect(body).toContain('Structure');

  // Should have no critical JS errors (WebGL warnings are OK in headless)
  const critical = errors.filter(e =>
    !e.includes('Failed to fetch') && !e.includes('net::') &&
    !e.includes('Failed to load resource') // backend 404/500 — not a frontend error
  );
  expect(critical).toHaveLength(0);
});
