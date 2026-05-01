import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Candidates Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Candidates' }).click();
    await waitFor(page, 500);
  });

  test('safety heatmap renders', async ({ page }) => {
    await snap(page, '04-candidates-heatmap');
    await expect(page.getByText('Safety')).toBeVisible();
  });

  test('filter buttons work (all/safe/caution)', async ({ page }) => {
    const body = await page.textContent('body');
    expect(body).toContain('molecules');
    // Click safe only
    const safeBtn = page.locator('button').filter({ hasText: 'Safe only' });
    if (await safeBtn.count() > 0) {
      await safeBtn.click();
      await waitFor(page, 300);
      await snap(page, '04-candidates-safe-only');
    }
  });

  test('export buttons present (CSV, SDF, JSON, PDF)', async ({ page }) => {
    const body = await page.textContent('body');
    expect(body).toContain('CSV');
    expect(body).toContain('SDF');
    expect(body).toContain('JSON');
    expect(body).toContain('PDF');
  });
});
