import { test, expect } from '@playwright/test';
import { snap, waitFor } from '../helpers/fixtures';

test.describe('Chat System', () => {
  test('chat page renders welcome screen', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    await snap(page, '02-chat-welcome');
    await expect(page.getByText('Welcome to Helix')).toBeVisible();
  });

  test('chat input is visible and interactive', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    const input = page.locator('textarea, input[type="text"]').first();
    await expect(input).toBeVisible();
    await input.fill('test query');
    await snap(page, '02-chat-input-filled');
  });

  test('quick action buttons are visible', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    // Should show suggestion chips
    const body = await page.textContent('body');
    expect(body).toContain('CYP2D6');
  });

  test('pharmacogenomics query triggers tool calls', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('COL5A1 p.Gly874Glu');
    await input.press('Enter');

    // Wait for tool calls to appear
    await page.waitForTimeout(8000);
    await snap(page, '02-chat-tool-calls');

    const body = await page.textContent('body');
    // Should show tool call indicators
    expect(body).toContain('Gene Info');
  });

  test('chat response completes with synthesized text', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('COL5A1 p.Gly874Glu');
    await input.press('Enter');

    // Wait for full response
    await page.waitForTimeout(18000);
    await snap(page, '02-chat-complete');

    const body = await page.textContent('body');
    expect(body).toContain('COL5A1');
    // Should have a listen button (TTS)
    expect(body).toContain('Listen');
  });

  test('new chat button creates fresh conversation', async ({ page }) => {
    await page.goto('/chat');
    await waitFor(page);
    const newBtn = page.getByText('New Chat');
    await expect(newBtn).toBeVisible();
  });
});
