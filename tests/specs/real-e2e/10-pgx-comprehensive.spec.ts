import { test, expect } from '@playwright/test';
import { TestRecorder, wait } from '../../helpers/real-e2e';
import { PGX_INTERACTIONS } from '../../helpers/test-data';

test.describe('Real E2E: Comprehensive Pharmacogenomics', () => {
  for (const pgx of PGX_INTERACTIONS) {
    test(`PGx: ${pgx.gene} + ${pgx.drug} (CPIC Level ${pgx.cpicLevel})`, async ({ page }) => {
      const rec = new TestRecorder(`pgx-${pgx.gene}-${pgx.drug}`.toLowerCase());

      await page.goto('/chat');
      await wait(page);

      const input = page.locator('textarea, input[type="text"]').first();
      await input.fill(pgx.query);
      await rec.capture(page, 'Query', `Typed: "${pgx.query}" — ${pgx.description}`);

      await input.press('Enter');
      await page.waitForTimeout(15000);

      const body = await page.textContent('body') ?? '';
      const foundKeywords = pgx.expectedKeywords.filter(kw =>
        body.toLowerCase().includes(kw.toLowerCase())
      );

      await rec.capture(page, 'Response',
        `Response received. Found ${foundKeywords.length}/${pgx.expectedKeywords.length} expected keywords. Missing: ${pgx.expectedKeywords.filter(kw => !foundKeywords.includes(kw)).join(', ') || 'none'}`,
        {
          gene: pgx.gene,
          drug: pgx.drug,
          cpicLevel: pgx.cpicLevel,
          expectedKeywords: pgx.expectedKeywords,
          foundKeywords,
          allFound: foundKeywords.length === pgx.expectedKeywords.length,
        }
      );

      // At minimum, the gene name should appear
      expect(body.toUpperCase()).toContain(pgx.gene.toUpperCase());

      rec.finish(`PGx test: ${pgx.gene} + ${pgx.drug} (CPIC ${pgx.cpicLevel}) — ${pgx.description}`);
    });
  }
});
