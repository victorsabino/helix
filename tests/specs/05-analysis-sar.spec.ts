import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — SAR Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'SAR' }).click();
    await waitFor(page, 500);
  });

  test('SAR table renders with molecules', async ({ page }) => {
    await snap(page, '05-sar-table');
    await expect(page.getByText('Structure-Activity')).toBeVisible();
  });

  test('table has property columns', async ({ page }) => {
    const body = await page.textContent('body');
    expect(body).toContain('Vina');
    expect(body).toContain('QED');
    expect(body).toContain('hERG');
    expect(body).toContain('AMES');
  });

  test('structure toggle works', async ({ page }) => {
    await page.getByText('Hide structures').click();
    await waitFor(page, 300);
    await snap(page, '05-sar-no-structures');
    await page.getByText('Show structures').click();
    await waitFor(page, 300);
    await snap(page, '05-sar-with-structures');
  });

  test('click two rows opens comparison panel', async ({ page }) => {
    const rows = page.locator('tbody tr');
    await rows.nth(0).click();
    await rows.nth(1).click();
    await waitFor(page, 500);
    await snap(page, '05-sar-compare');
    await expect(page.getByText('Molecule Comparison')).toBeVisible();
  });
});
