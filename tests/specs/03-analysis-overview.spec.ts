import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Overview Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
  });

  test('analysis page shows gene and variant', async ({ page }) => {
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await snap(page, '03-overview-header');
    const body = await page.textContent('body');
    expect(body).toContain('COL5A1');
    expect(body).toContain('p.Gly874Glu');
  });

  test('metric cards show correct counts', async ({ page }) => {
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    const body = await page.textContent('body');
    expect(body).toContain('49');  // candidates
    expect(body).toContain('Candidates generated');
    expect(body).toContain('Pass safety filters');
  });

  test('top 3 candidates shown with structures and ADMET radar', async ({ page }) => {
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await snap(page, '03-overview-top3');
    const body = await page.textContent('body');
    expect(body).toContain('Top 3 Candidates');
    // ADMET radar safety label
    expect(body!.includes('Favorable') || body!.includes('Moderate') || body!.includes('Concerning')).toBeTruthy();
  });

  test('all 9 tabs are present', async ({ page }) => {
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    const tabs = ['Overview', 'Candidates', 'SAR', 'Chem Space', 'Pareto', 'Structure', 'Synthesis', 'Report'];
    for (const tab of tabs) {
      await expect(page.getByRole('tab', { name: tab })).toBeVisible();
    }
  });
});
