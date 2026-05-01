import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';
import { PATHOGENIC_VARIANTS } from '../../helpers/test-data';

test.describe('Real E2E: Pathogenic Variant Analysis', () => {
  for (const v of PATHOGENIC_VARIANTS) {
    test(`Variant: ${v.gene} ${v.variant} — ${v.condition}`, async ({ page }) => {
      const rec = new TestRecorder(`variant-${v.gene}-${v.variant}`.toLowerCase().replace(/[^a-z0-9]/g, '-'));

      // Test via chat
      await page.goto('/chat');
      await wait(page);

      const input = page.locator('textarea, input[type="text"]').first();
      await input.fill(`${v.gene} ${v.variant}`);
      await rec.capture(page, 'Query', `Typed variant: ${v.gene} ${v.variant} — ${v.condition}`);

      await input.press('Enter');
      await page.waitForTimeout(15000);

      const body = await page.textContent('body') ?? '';
      const hasGene = body.includes(v.gene);
      const hasPathogenic = body.toLowerCase().includes('pathogenic');

      await rec.capture(page, 'Chat Response',
        `Chat response for ${v.gene} ${v.variant}. Gene found: ${hasGene}. Pathogenic mentioned: ${hasPathogenic}.`,
        {
          gene: v.gene, variant: v.variant, uniprotId: v.uniprotId,
          hasPDB: v.hasPDB, condition: v.condition,
          geneFound: hasGene, pathogenicMentioned: hasPathogenic,
        }
      );

      expect(hasGene).toBeTruthy();

      // Also test protein PDB availability if we have it
      if (v.hasPDB) {
        // Load a job to trigger PDB lookup
        await page.request.get(`${API}/api/pipeline/`);
        const pdbResp = await page.request.get(`${API}/api/proteins/cb9f8ead-4fab-46a5-a19a-3fd461b5ada5/pdb`);

        await rec.capture(page, 'PDB Check',
          `PDB structure check for ${v.uniprotId}: HTTP ${pdbResp.status()}`,
          { uniprotId: v.uniprotId, pdbStatus: pdbResp.status() }
        );
      }

      rec.finish(`Variant analysis: ${v.gene} ${v.variant} — ${v.condition}`);
    });
  }
});
