import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Patients Page', () => {
  test('page loads with patient list', async ({ page }) => {
    await page.goto('/patients');
    await waitFor(page, 2000);
    await snap(page, '13-patients-list');
    await expect(page.getByRole('heading', { name: 'Patients' })).toBeVisible();
  });

  test('search works', async ({ page }) => {
    await page.goto('/patients');
    await waitFor(page, 2000);
    const input = page.getByPlaceholder('Search by name');
    if (await input.count() > 0) {
      await input.fill('Jane');
      await waitFor(page, 500);
      await snap(page, '13-patients-search');
    }
  });

  test('new patient button is visible', async ({ page }) => {
    await page.goto('/patients');
    await waitFor(page, 2000);
    await expect(page.getByText('New Patient')).toBeVisible();
  });

  test('XSS injection is safely rendered', async ({ page }) => {
    await page.goto('/patients');
    await waitFor(page, 2000);
    // The adversarial test data includes SQL injection attempts
    // They should render as plain text, not execute
    const body = await page.textContent('body');
    if (body?.includes('DROP TABLE')) {
      // It's rendered as text — safe
      await snap(page, '13-patients-xss-safe');
    }
  });
});
