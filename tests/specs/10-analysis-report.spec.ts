import { test, expect } from '@playwright/test';
import { snap, waitFor, fetchMolecules, seedRun } from '../helpers/fixtures';

test.describe('Analysis — Report Tab', () => {
  test.beforeEach(async ({ page }) => {
    const molecules = await fetchMolecules(page);
    await seedRun(page, molecules);
    await page.goto('/analysis/test-run-001');
    await waitFor(page, 2000);
    await page.getByRole('tab', { name: 'Report' }).click();
    await waitFor(page, 500);
  });

  test('report renders with gene and variant', async ({ page }) => {
    await snap(page, '10-report-full');
    const body = await page.textContent('body');
    expect(body).toContain('Therapeutic Candidate Report');
    expect(body).toContain('COL5A1');
    expect(body).toContain('Methodology');
  });

  test('report shows top candidates with scores', async ({ page }) => {
    const body = await page.textContent('body');
    expect(body).toContain('Candidate 1');
    expect(body).toContain('Binding strength');
    expect(body).toContain('Drug-likeness');
    expect(body).toContain('Safety profile');
  });

  test('export buttons present', async ({ page }) => {
    await expect(page.getByText('Export PDF')).toBeVisible();
    await expect(page.getByText('Print')).toBeVisible();
  });
});
