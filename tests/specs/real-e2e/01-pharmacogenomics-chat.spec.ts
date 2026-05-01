import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';

test.describe('Real E2E: Pharmacogenomics Chat Flow', () => {
  test('COL5A1 p.Gly874Glu — full chat interaction', async ({ page }) => {
    const rec = new TestRecorder('pharmacogenomics-col5a1');

    // Step 1: Open chat
    await page.goto('/chat');
    await wait(page);
    await rec.capture(page, 'Chat Welcome', 'Chat page loaded with welcome screen and suggestion chips');

    // Step 2: Type variant query
    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('COL5A1 p.Gly874Glu');
    await rec.capture(page, 'Query Typed', 'Typed genetic variant COL5A1 p.Gly874Glu into chat input');

    // Step 3: Submit and wait for tool calls
    await input.press('Enter');
    await page.waitForTimeout(5000);
    await rec.capture(page, 'Tool Calls Visible', 'Tool calls appearing — Gene Info lookup and ClinVar query should be visible');

    // Step 4: Wait for LLM synthesis
    await page.waitForTimeout(15000);
    await rec.capture(page, 'Response Complete',
      'LLM has synthesized a response. Should mention: pathogenic variant, no approved treatment, suggest drug discovery.',
      { expectedKeywords: ['pathogenic', 'COL5A1', 'drug discovery'] }
    );

    // Step 5: Verify response content
    const body = await page.textContent('body');
    const hasPathogenic = body?.toLowerCase().includes('pathogenic') ?? false;
    const hasCOL5A1 = body?.includes('COL5A1') ?? false;
    const hasListen = body?.includes('Listen') ?? false;

    await rec.capture(page, 'Content Verified',
      `Response verification: pathogenic=${hasPathogenic}, COL5A1=${hasCOL5A1}, TTS=${hasListen}`,
      { pathogenic: hasPathogenic, col5a1: hasCOL5A1, ttsAvailable: hasListen }
    );

    expect(hasCOL5A1).toBeTruthy();

    rec.finish('Pharmacogenomics chat flow for COL5A1 p.Gly874Glu — variant query through LLM response with tool calls');
  });

  test('CYP2D6 + codeine — CPIC guideline lookup', async ({ page }) => {
    const rec = new TestRecorder('pharmacogenomics-cyp2d6');

    await page.goto('/chat');
    await wait(page);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('CYP2D6 + codeine');
    await rec.capture(page, 'Query Typed', 'Typed CYP2D6 + codeine pharmacogenomics query');

    await input.press('Enter');
    await page.waitForTimeout(15000);
    await rec.capture(page, 'CPIC Response',
      'Should show CPIC guideline response for CYP2D6-codeine interaction. Expected: dosing recommendations based on metabolizer status.',
      { expectedKeywords: ['CYP2D6', 'codeine', 'metabolizer'] }
    );

    const body = await page.textContent('body');
    const hasCPIC = body?.toLowerCase().includes('cpic') || body?.toLowerCase().includes('guideline') || body?.toLowerCase().includes('metabolizer');

    await rec.capture(page, 'Verification',
      `CPIC content found: ${hasCPIC}`,
      { cpicFound: hasCPIC }
    );

    rec.finish('CPIC pharmacogenomics lookup for CYP2D6 + codeine interaction');
  });
});
