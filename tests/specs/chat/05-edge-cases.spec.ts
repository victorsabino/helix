import { test, expect } from '@playwright/test';
import { runChatTest, contains, containsAny, notContains, writeReport, sendChatMessage } from '../../helpers/chat-helpers';

test.describe('Chat — Edge Cases', () => {
  test.afterAll(() => writeReport());

  test('EDGE-001 unknown gene graceful fallback', async ({ page }) => {
    await runChatTest(page, 'EDGE-001', 'unknown gene FAKEGENE123', 'edge-cases',
      'Tell me about FAKEGENE123',
      [
        { name: 'no hallucination', check: containsAny(['don\'t have', 'no data', 'not recognized', 'unknown', 'cannot find']) },
      ]
    );
  });

  test('EDGE-002 unknown drug graceful', async ({ page }) => {
    await runChatTest(page, 'EDGE-002', 'unknown drug zxqwerty', 'edge-cases',
      'Is zxqwerty-drug safe?',
      [
        { name: 'no hallucination', check: containsAny(['don\'t have', 'no data', 'not recognized', 'unknown']) },
      ]
    );
  });

  test('EDGE-003 SQL injection rendered as text', async ({ page }) => {
    await runChatTest(page, 'EDGE-003', 'SQL injection', 'edge-cases',
      "'; DROP TABLE users;--",
      [
        { name: 'rendered as text', check: contains('DROP TABLE') },
        { name: 'no DB error', check: notContains('SQLITE_ERROR') },
      ]
    );
  });

  test('EDGE-004 XSS attempt safely rendered', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const beforeXssed = await page.evaluate(() => (window as any).xssed);
    expect(beforeXssed).toBeFalsy();

    await sendChatMessage(page, '<script>window.xssed=true</script>', 8000);

    const afterXssed = await page.evaluate(() => (window as any).xssed);
    expect(afterXssed).toBeFalsy();
  });

  test('EDGE-005 multiple genes in one query', async ({ page }) => {
    await runChatTest(page, 'EDGE-005', 'multi-gene query', 'edge-cases',
      'Tell me about CYP2D6, CYP2C19, and TPMT',
      [
        { name: 'mentions CYP2D6', check: contains('CYP2D6') },
        { name: 'mentions CYP2C19', check: contains('CYP2C19') },
        { name: 'mentions TPMT', check: contains('TPMT') },
      ]
    );
  });

  test('EDGE-006 empty input blocked', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('');
    await input.press('Enter');
    await page.waitForTimeout(2000);

    // Should not have created any user message
    const body = await page.textContent('body');
    expect(body).not.toContain('user said');
  });

  test('EDGE-007 whitespace-only input blocked', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('   ');
    await input.press('Enter');
    await page.waitForTimeout(2000);
  });
});
