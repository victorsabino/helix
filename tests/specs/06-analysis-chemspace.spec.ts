import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Chem Space Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Chem Space' }).click();
  });

  test('t-SNE scatter plot renders', async ({ page }) => {
    await page.waitForTimeout(8000); // t-SNE computation
    await snap(page, '06-chemspace-scatter');
    await expect(page.getByText('Chemical Space')).toBeVisible();
  });

  test('color-by buttons switch coloring', async ({ page }) => {
    await page.waitForTimeout(8000);
    await page.getByText('QED', { exact: true }).click();
    await waitFor(page, 500);
    await snap(page, '06-chemspace-color-qed');
    await page.getByText('Safety', { exact: true }).click();
    await waitFor(page, 500);
    await snap(page, '06-chemspace-color-safety');
  });
});
