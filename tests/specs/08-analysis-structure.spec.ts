import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Structure Tab (Mol*)', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    // Pre-load job in backend memory
    await page.request.get('http://localhost:8001/api/pipeline/cb9f8ead-4fab-46a5-a19a-3fd461b5ada5');
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Structure' }).click();
  });

  test('Mol* viewer container renders', async ({ page }) => {
    await page.waitForTimeout(3000);
    await snap(page, '08-structure-molstar');
    await expect(page.getByText('Protein Structure')).toBeVisible();
  });

  test('no critical JS errors', async ({ page }) => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error' && !msg.text().includes('Failed to load resource') && !msg.text().includes('WebGL'))
        errors.push(msg.text());
    });
    await page.waitForTimeout(5000);
    expect(errors).toHaveLength(0);
  });
});
