import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('New Analysis Page', () => {
  test('form renders with gene and variant inputs', async ({ page }) => {
    await page.goto('/new');
    await waitFor(page);
    await snap(page, '15-new-analysis-form');
    await expect(page.getByRole('heading', { name: 'New Analysis' })).toBeVisible();
    await expect(page.getByText('Gene symbol')).toBeVisible();
    await expect(page.getByText('Variant (HGVS)')).toBeVisible();
  });

  test('has placeholder values in inputs', async ({ page }) => {
    await page.goto('/new');
    await waitFor(page);
    // Placeholders aren't in textContent — check input values/placeholders
    const geneInput = page.locator('input').first();
    const placeholder = await geneInput.getAttribute('placeholder');
    expect(placeholder || '').toBeTruthy();
  });

  test('start analysis button visible', async ({ page }) => {
    await page.goto('/new');
    await waitFor(page);
    await expect(page.getByText('Start Analysis')).toBeVisible();
  });
});
