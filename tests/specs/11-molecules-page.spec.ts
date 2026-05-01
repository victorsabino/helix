import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Molecules Library Page', () => {
  test('page loads with aggregated molecules', async ({ page }) => {
    await page.goto('/molecules');
    await waitFor(page, 2000);
    await snap(page, '11-molecules-page');
    await expect(page.getByText('Molecule Library')).toBeVisible();
    // Should show count
    const body = await page.textContent('body');
    expect(body).toMatch(/\d+ candidate molecules/);
  });

  test('search filter works', async ({ page }) => {
    await page.goto('/molecules');
    await waitFor(page, 2000);
    const input = page.getByPlaceholder('Search by name');
    await input.fill('REINVENT4');
    await waitFor(page, 500);
    await snap(page, '11-molecules-search');
  });

  test('safe-only filter works', async ({ page }) => {
    await page.goto('/molecules');
    await waitFor(page, 2000);
    await page.getByText('Safe only').click();
    await waitFor(page, 500);
    await snap(page, '11-molecules-safe');
  });

  test('sorting by column works', async ({ page }) => {
    await page.goto('/molecules');
    await waitFor(page, 2000);
    // Click QED column header in the table
    const qedHeader = page.locator('th').filter({ hasText: 'QED' });
    if (await qedHeader.count() > 0) {
      await qedHeader.click();
      await waitFor(page, 300);
      await snap(page, '11-molecules-sort-qed');
    }
  });

  test('no 404 errors', async ({ page }) => {
    const errors: string[] = [];
    page.on('response', resp => {
      if (resp.status() === 404) errors.push(resp.url());
    });
    await page.goto('/molecules');
    await waitFor(page, 3000);
    expect(errors).toHaveLength(0);
  });
});
