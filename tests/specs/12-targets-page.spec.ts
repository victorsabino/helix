import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Targets Page', () => {
  test('page loads with analyzed targets', async ({ page }) => {
    await page.goto('/targets');
    await waitFor(page, 2000);
    await snap(page, '12-targets-page');
    await expect(page.getByRole('heading', { name: 'Targets' })).toBeVisible();
  });

  test('tabs work (Analyzed / CPIC / All)', async ({ page }) => {
    await page.goto('/targets');
    await waitFor(page, 2000);
    const cpicTab = page.locator('button').filter({ hasText: 'CPIC Pharmacogenes' });
    if (await cpicTab.count() > 0) {
      await cpicTab.click();
      await waitFor(page, 500);
      await snap(page, '12-targets-cpic');
    }
  });

  test('search filter works', async ({ page }) => {
    await page.goto('/targets');
    await waitFor(page, 2000);
    await page.getByPlaceholder('Search genes').fill('COL');
    await waitFor(page, 500);
    await snap(page, '12-targets-search');
  });

  test('no 404 errors', async ({ page }) => {
    const errors: string[] = [];
    page.on('response', resp => {
      if (resp.status() === 404) errors.push(resp.url());
    });
    await page.goto('/targets');
    await waitFor(page, 3000);
    expect(errors).toHaveLength(0);
  });
});
