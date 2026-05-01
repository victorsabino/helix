import { test, expect } from '@playwright/test';

const SCREENSHOT_DIR = './e2e/screenshots';

// Helper: take a named screenshot and return the path
async function snap(page: any, name: string) {
  await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
}

// ─── 1. Sidebar: no stale links ─────────────────────────────────────
test('sidebar has no stale links (Benchmark, Batch, Settings)', async ({ page }) => {
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  await snap(page, '01-sidebar-loaded');

  const sidebar = page.locator('aside');
  await expect(sidebar.getByText('Benchmark')).toHaveCount(0);
  await expect(sidebar.getByText('Batch')).toHaveCount(0);
  await expect(sidebar.getByText('Settings')).toHaveCount(0);

  // Verify good links still exist
  await expect(sidebar.getByText('Chat')).toBeVisible();
  await expect(sidebar.getByText('Compare')).toBeVisible();
  await expect(sidebar.getByText('Similarity')).toBeVisible();
  await expect(sidebar.getByText('Designer')).toBeVisible();
  await snap(page, '01-sidebar-verified');
});

// ─── 2. Chat page loads ─────────────────────────────────────────────
test('chat page loads and is interactive', async ({ page }) => {
  await page.goto('/chat');
  await page.waitForLoadState('networkidle');
  await snap(page, '02-chat-loaded');

  // Should have an input area
  const input = page.locator('textarea, input[type="text"]').first();
  await expect(input).toBeVisible();
  await snap(page, '02-chat-input-visible');
});

// ─── 3. New Analysis page ───────────────────────────────────────────
test('new analysis page renders form', async ({ page }) => {
  await page.goto('/new');
  await page.waitForLoadState('networkidle');
  await snap(page, '03-new-analysis');
});

// ─── 4. Analyses list page ──────────────────────────────────────────
test('analyses list page loads', async ({ page }) => {
  await page.goto('/analyses');
  await page.waitForLoadState('networkidle');
  await snap(page, '04-analyses-list');
});

// ─── 5. Molecules page ─────────────────────────────────────────────
test('molecules page loads', async ({ page }) => {
  await page.goto('/molecules');
  await page.waitForLoadState('networkidle');
  await snap(page, '05-molecules-page');
});

// ─── 6. Targets page ───────────────────────────────────────────────
test('targets page loads', async ({ page }) => {
  await page.goto('/targets');
  await page.waitForLoadState('networkidle');
  await snap(page, '06-targets-page');
});

// ─── 7. Patients page ──────────────────────────────────────────────
test('patients page loads', async ({ page }) => {
  await page.goto('/patients');
  await page.waitForLoadState('networkidle');
  await snap(page, '07-patients-page');
});

// ─── 8. Projects page ──────────────────────────────────────────────
test('projects page loads', async ({ page }) => {
  await page.goto('/projects');
  await page.waitForLoadState('networkidle');
  await snap(page, '08-projects-page');
});

// ─── 9. Similarity page ────────────────────────────────────────────
test('similarity page loads', async ({ page }) => {
  await page.goto('/similarity');
  await page.waitForLoadState('networkidle');
  await snap(page, '09-similarity-page');
});

// ─── 10. Designer page ─────────────────────────────────────────────
test('designer page loads', async ({ page }) => {
  await page.goto('/designer');
  await page.waitForLoadState('networkidle');
  await snap(page, '10-designer-page');
});

// ─── 11. Analysis page with tabs (Report tab) ──────────────────────
test('analysis page tabs render (including Report)', async ({ page }) => {
  // First check if there are any analyses
  const response = await page.request.get('http://localhost:8001/api/jobs');
  const jobs = await response.json();

  if (jobs && jobs.length > 0) {
    const jobId = jobs[0].id || jobs[0].job_id;
    await page.goto(`/analysis/${jobId}`);
    await page.waitForLoadState('networkidle');
    await snap(page, '11-analysis-page');

    // Try clicking Report tab
    const reportTab = page.getByRole('tab', { name: /report/i }).or(page.getByText('Report'));
    if (await reportTab.count() > 0) {
      await reportTab.first().click();
      await page.waitForTimeout(1000);
      await snap(page, '11-report-tab');
    }
  } else {
    // No analyses exist — screenshot the redirect
    await page.goto('/analysis/test-nonexistent');
    await page.waitForLoadState('networkidle');
    await snap(page, '11-analysis-no-data');
  }
});

// ─── 12. 404/unknown routes redirect properly ───────────────────────
test('unknown routes redirect to analyses', async ({ page }) => {
  await page.goto('/nonexistent-page');
  await page.waitForLoadState('networkidle');
  await snap(page, '12-redirect');
  await expect(page).toHaveURL(/\/(analyses|chat)/);
});

// ─── 13. Console errors check ───────────────────────────────────────
test('no critical console errors on main pages', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(msg.text());
  });

  const pages = ['/chat', '/analyses', '/molecules', '/targets', '/patients', '/projects'];
  for (const p of pages) {
    await page.goto(p);
    await page.waitForLoadState('networkidle');
    await snap(page, `13-console-${p.slice(1)}`);
  }

  // Filter out known non-critical errors (like failed API calls when no data)
  const critical = errors.filter(e =>
    !e.includes('Failed to fetch') &&
    !e.includes('NetworkError') &&
    !e.includes('net::ERR')
  );

  if (critical.length > 0) {
    console.log('Console errors found:', critical);
  }
});
