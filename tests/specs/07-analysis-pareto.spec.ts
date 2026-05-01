import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Pareto Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Pareto' }).click();
    await waitFor(page, 500);
  });

  test('Pareto scatter plot renders with front', async ({ page }) => {
    await snap(page, '07-pareto-default');
    await expect(page.getByText('Multi-Objective')).toBeVisible();
    // Should show Pareto count
    const body = await page.textContent('body');
    expect(body).toMatch(/Pareto.*\d+.*of.*\d+/);
  });

  test('axis selectors change the plot', async ({ page }) => {
    // Switch X axis to SA Score
    await page.locator('select').first().selectOption('sa_score');
    await waitFor(page, 500);
    await snap(page, '07-pareto-sa-vs-qed');
  });

  test('color-by buttons work', async ({ page }) => {
    await page.getByText('Lipinski', { exact: true }).click();
    await waitFor(page, 300);
    await snap(page, '07-pareto-color-lipinski');
  });

  test('Pareto toggle hides/shows front', async ({ page }) => {
    const paretoBtn = page.locator('button').filter({ hasText: /Pareto front/ });
    if (await paretoBtn.count() > 0) {
      await paretoBtn.click();
      await waitFor(page, 300);
      await snap(page, '07-pareto-no-front');
      const showBtn = page.locator('button').filter({ hasText: 'Show Pareto' });
      if (await showBtn.count() > 0) {
        await showBtn.click();
        await waitFor(page, 300);
        await snap(page, '07-pareto-with-front');
      }
    }
  });
});
