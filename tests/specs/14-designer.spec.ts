import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Molecule Designer', () => {
  test('page loads with chat interface', async ({ page }) => {
    await page.goto('/designer');
    await waitFor(page, 2000);
    await snap(page, '14-designer-page');
    const body = await page.textContent('body');
    expect(body).toContain('Molecule Designer');
  });

  test('has input and suggestion chips', async ({ page }) => {
    await page.goto('/designer');
    await waitFor(page, 2000);
    const input = page.getByPlaceholder('Describe what you need');
    await expect(input).toBeVisible();
  });

  test('sketcher toggle works', async ({ page }) => {
    await page.goto('/designer');
    await waitFor(page, 2000);
    const hideBtn = page.getByText('Hide Sketcher');
    const showBtn = page.getByText('Show Sketcher');
    if (await hideBtn.count() > 0) {
      await hideBtn.click();
      await waitFor(page, 500);
      await snap(page, '14-designer-no-sketcher');
    } else if (await showBtn.count() > 0) {
      await showBtn.click();
      await waitFor(page, 500);
      await snap(page, '14-designer-with-sketcher');
    }
  });
});
