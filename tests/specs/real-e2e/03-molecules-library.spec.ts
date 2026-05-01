import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';

test.describe('Real E2E: Molecules Library', () => {
  test('browse and filter molecule library', async ({ page }) => {
    const rec = new TestRecorder('molecules-library');

    await page.goto('/molecules');
    await wait(page, 2000);

    // Full library view
    const body = await page.textContent('body');
    const countMatch = body?.match(/(\d+) candidate molecules from (\d+) pipeline runs/);
    await rec.capture(page, 'Library Overview',
      `Molecule library loaded. ${countMatch?.[1] ?? '?'} molecules from ${countMatch?.[2] ?? '?'} pipeline runs. Shows sortable table with Name, Target, Vina, QED, MW, Safety, Lipinski.`,
      { totalMolecules: countMatch?.[1], pipelineRuns: countMatch?.[2] }
    );

    // Sort by QED descending
    const qedHeader = page.locator('th').filter({ hasText: 'QED' });
    await qedHeader.click();
    await wait(page, 300);
    await qedHeader.click(); // click twice for descending
    await wait(page, 300);
    await rec.capture(page, 'Sorted by QED (descending)',
      'Molecules sorted by QED score, highest first. Top molecules should have QED > 0.5 (drug-like).',
      { sort: 'qed_desc' }
    );

    // Filter: safe only
    await page.getByText('Safe only').click();
    await wait(page, 500);
    await rec.capture(page, 'Safe Only Filter',
      'Filtered to show only molecules passing safety checks (hERG < 0.5 AND AMES < 0.5). Count should be lower.',
      { filter: 'safe_only' }
    );

    // Search
    await page.getByText('Safe only').click(); // toggle off
    await page.getByPlaceholder('Search by name').fill('REINVENT4-001');
    await wait(page, 500);
    await rec.capture(page, 'Search Results',
      'Searched for specific molecule name. Should show matching results.',
      { search: 'REINVENT4-001' }
    );

    rec.finish('Molecules library browsing — sort, filter, search across all pipeline runs');
  });
});
