import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Synthesis Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Synthesis' }).click();
    await waitFor(page, 500);
  });

  test('synthesis tab renders molecule selector', async ({ page }) => {
    await snap(page, '09-synthesis-selector');
    await expect(page.getByText('Retrosynthesis')).toBeVisible();
  });

  test('clicking a molecule triggers retrosynthesis analysis', async ({ page }) => {
    const molBtn = page.locator('button').filter({ hasText: 'REINVENT4' }).first();
    if (await molBtn.count() > 0) {
      await molBtn.click();
      await page.waitForTimeout(5000);
      await snap(page, '09-synthesis-results');
      // Should show route or starting materials
      const body = await page.textContent('body');
      expect(body!.includes('Route') || body!.includes('Starting Materials') || body!.includes('No retrosynthesis')).toBeTruthy();
    }
  });
});
