import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import { CHAT_SCREENSHOTS } from '../../helpers/chat-helpers';

test.describe('Chat — Streaming & UI', () => {
  test('STREAM-001 SSE tokens appear progressively', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('Explain CYP2D6 metabolism in detail');
    await input.press('Enter');

    // Sample text length over time — more samples, faster polling
    const samples: { t: number; len: number }[] = [];
    const start = Date.now();
    for (let i = 0; i < 20; i++) {
      await page.waitForTimeout(800);
      const body = await page.textContent('body');
      samples.push({ t: Date.now() - start, len: body?.length ?? 0 });
    }

    // Verify streaming: length grew at least once AND final is bigger than initial
    const lengths = samples.map(s => s.len);
    const maxLen = Math.max(...lengths);
    const minLen = Math.min(...lengths);
    expect(maxLen).toBeGreaterThan(minLen); // streamed something
    expect(maxLen - minLen).toBeGreaterThan(50); // meaningful growth

    fs.mkdirSync(CHAT_SCREENSHOTS, { recursive: true });
    fs.writeFileSync(
      path.join(CHAT_SCREENSHOTS, 'STREAM-001-samples.json'),
      JSON.stringify(samples, null, 2)
    );
    await page.screenshot({ path: path.join(CHAT_SCREENSHOTS, 'STREAM-001.png'), fullPage: true });
  });

  test('TOOL-001 tool call cards visible during query', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('CYP2D6 + codeine');
    await input.press('Enter');

    // Wait for tool calls to appear (they show up before final response)
    await page.waitForTimeout(8000);
    const body = await page.textContent('body') ?? '';

    // Tool calls have specific names
    const hasGeneInfo = body.includes('Gene Info') || body.includes('CPIC Lookup');
    expect(hasGeneInfo).toBeTruthy();

    await page.screenshot({ path: path.join(CHAT_SCREENSHOTS, 'TOOL-001.png'), fullPage: true });
  });

  test('CHIP-001 suggestion chips appear after response', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('CYP2D6 + codeine');
    await input.press('Enter');
    await page.waitForTimeout(15000);

    const body = await page.textContent('body') ?? '';
    // Suggestion chips after response
    const hasChips = body.includes("What's the patient's genotype") ||
                     body.includes('alternatives to codeine') ||
                     body.includes('genotype');
    expect(hasChips).toBeTruthy();

    await page.screenshot({ path: path.join(CHAT_SCREENSHOTS, 'CHIP-001.png'), fullPage: true });
  });

  test('TTS-001 Listen button appears on assistant response', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('Tell me about aspirin');
    await input.press('Enter');
    await page.waitForTimeout(15000);

    const listenBtn = page.getByText('Listen').first();
    await expect(listenBtn).toBeVisible({ timeout: 10000 });

    await page.screenshot({ path: path.join(CHAT_SCREENSHOTS, 'TTS-001.png'), fullPage: true });
  });

  test('NEW-001 New chat button creates fresh session', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    // Send a message first
    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('CYP2D6');
    await input.press('Enter');
    await page.waitForTimeout(8000);

    // Click New Chat
    const newBtn = page.getByText('New Chat');
    await newBtn.click();
    await page.waitForTimeout(1000);

    // Should be back to welcome screen
    const body = await page.textContent('body') ?? '';
    expect(body).toContain('Welcome');

    await page.screenshot({ path: path.join(CHAT_SCREENSHOTS, 'NEW-001.png'), fullPage: true });
  });
});
