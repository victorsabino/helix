import { test, expect } from '@playwright/test';
import { TestRecorder, wait } from '../../helpers/real-e2e';

test.describe('Real E2E: Molecule Designer', () => {
  test('generate and score a molecule', async ({ page }) => {
    const rec = new TestRecorder('designer-generate');

    await page.goto('/designer');
    await wait(page, 2000);
    await rec.capture(page, 'Designer Welcome',
      'Molecule Designer page with chat interface and JSME sketcher. Suggestion chips: "Design a molecule for TP53", "Create a kinase inhibitor".'
    );

    // Type a design request
    const input = page.getByPlaceholder('Describe what you need');
    await input.fill('Design a molecule for TP53 with good oral bioavailability');
    await rec.capture(page, 'Query Typed', 'Typed molecule design request targeting TP53');

    await input.press('Enter');
    // Wait for REINVENT4 generation + scoring
    await page.waitForTimeout(20000);
    await rec.capture(page, 'Generation Complete',
      'REINVENT4 should have generated candidates, scored with RDKit, and picked the best one. Tool calls visible: REINVENT4 Sampling, RDKit Scoring.',
      { action: 'generate' }
    );

    // Check if a molecule was generated
    const body = await page.textContent('body');
    const hasScoring = body?.includes('QED') || body?.includes('MW') || body?.includes('Scoring');
    await rec.capture(page, 'Result Verification',
      `Molecule generation result. Scoring visible: ${hasScoring}`,
      { scoringVisible: hasScoring }
    );

    rec.finish('Molecule Designer — generate and score a TP53 candidate');
  });
});
