import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';
import { COMPARISON_PAIRS } from '../../helpers/test-data';

test.describe('Real E2E: Molecule Pair Comparison', () => {
  for (const pair of COMPARISON_PAIRS) {
    test(`Compare: ${pair.name}`, async ({ page, request }) => {
      const rec = new TestRecorder(`compare-${pair.name.toLowerCase().replace(/\s+/g, '-')}`);

      // Verify both SMILES are valid via retrosynthesis endpoint
      const respA = await request.post(`${API}/api/retrosynthesis/analyze`, {
        data: { smiles: pair.moleculeA.smiles },
      });
      const respB = await request.post(`${API}/api/retrosynthesis/analyze`, {
        data: { smiles: pair.moleculeB.smiles },
      });
      expect(respA.status()).toBe(200);
      expect(respB.status()).toBe(200);

      // Use the molecule designer to score both
      await page.goto('/designer');
      await wait(page);

      // Score molecule A
      const input = page.getByPlaceholder('Describe what you need');
      await input.fill(`Score this molecule: ${pair.moleculeA.smiles}`);
      await rec.capture(page, `Score ${pair.moleculeA.name}`,
        `Scoring ${pair.moleculeA.name}: ${pair.moleculeA.safetyNote}`
      );
      await input.press('Enter');
      await page.waitForTimeout(10000);
      await rec.capture(page, `${pair.moleculeA.name} Result`,
        `Scoring result for ${pair.moleculeA.name}. Safety note: ${pair.moleculeA.safetyNote}`,
        { smiles: pair.moleculeA.smiles, safetyNote: pair.moleculeA.safetyNote }
      );

      // Open new chat for molecule B
      await page.goto('/designer');
      await wait(page);
      const input2 = page.getByPlaceholder('Describe what you need');
      await input2.fill(`Score this molecule: ${pair.moleculeB.smiles}`);
      await input2.press('Enter');
      await page.waitForTimeout(10000);
      await rec.capture(page, `${pair.moleculeB.name} Result`,
        `Scoring result for ${pair.moleculeB.name}. Safety note: ${pair.moleculeB.safetyNote}. Key difference: ${pair.keyDifference}`,
        { smiles: pair.moleculeB.smiles, safetyNote: pair.moleculeB.safetyNote, keyDifference: pair.keyDifference }
      );

      rec.finish(`Molecule comparison: ${pair.name} — ${pair.keyDifference}`);
    });
  }
});
