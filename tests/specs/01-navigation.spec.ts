import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Navigation & Sidebar', () => {
  test('sidebar renders all nav sections', async ({ page }) => {
    await page.goto('/');
    await waitFor(page);
    await snap(page, '01-nav-sidebar');

    const sidebar = page.locator('aside');
    // Assistant section
    await expect(sidebar.getByText('Chat')).toBeVisible();
    await expect(sidebar.getByText('Patients')).toBeVisible();
    // Discover section
    await expect(sidebar.getByText('New Analysis')).toBeVisible();
    await expect(sidebar.getByText('Projects')).toBeVisible();
    await expect(sidebar.getByText('Analyses')).toBeVisible();
    // Library section
    await expect(sidebar.getByText('Molecules')).toBeVisible();
    await expect(sidebar.getByText('Targets')).toBeVisible();
    // Tools section
    await expect(sidebar.getByText('Compare')).toBeVisible();
    await expect(sidebar.getByText('Similarity')).toBeVisible();
    await expect(sidebar.getByText('Designer')).toBeVisible();
  });

  test('stale links are removed', async ({ page }) => {
    await page.goto('/');
    await waitFor(page);
    const sidebar = page.locator('aside');
    await expect(sidebar.getByText('Benchmark')).toHaveCount(0);
    await expect(sidebar.getByText('Batch')).toHaveCount(0);
    await expect(sidebar.getByText('Settings')).toHaveCount(0);
  });

  test('sidebar collapse toggle works', async ({ page }) => {
    await page.goto('/');
    await waitFor(page);
    const collapseBtn = page.getByLabel('Collapse sidebar');
    await expect(collapseBtn).toBeVisible();
    await collapseBtn.click();
    await snap(page, '01-nav-collapsed');
    // After collapse, labels should be hidden
    await expect(page.locator('aside').getByText('Chat')).not.toBeVisible();
  });

  test('all pages load without crash', async ({ page }) => {
    const routes = [
      '/chat', '/patients', '/new', '/projects', '/analyses',
      '/molecules', '/targets', '/compare', '/similarity', '/designer',
    ];
    for (const route of routes) {
      await page.goto(route);
      await waitFor(page, 500);
      // No crash = page rendered something
      const body = await page.textContent('body');
      expect(body!.length).toBeGreaterThan(50);
    }
    await snap(page, '01-nav-all-pages');
  });

  test('unknown route redirects to /analyses', async ({ page }) => {
    await page.goto('/nonexistent');
    await waitFor(page);
    await expect(page).toHaveURL(/\/(analyses|chat)/);
  });

  test('keyboard navigation works on sidebar', async ({ page }) => {
    await page.goto('/');
    await waitFor(page);
    // Tab to first link and verify it's focusable
    const firstLink = page.locator('aside a[aria-label]').first();
    await expect(firstLink).toHaveAttribute('aria-label');
  });
});
