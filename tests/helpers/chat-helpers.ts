import { type Page, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';

export const CHAT_SCREENSHOTS = path.resolve(__dirname, '../screenshots/chat');

export interface ChatTestResult {
  testId: string;
  name: string;
  category: string;
  passed: boolean;
  assertions: { name: string; passed: boolean; actual?: string; expected?: string }[];
  responseText: string;
  screenshot: string;
  duration_ms: number;
}

const _results: ChatTestResult[] = [];

export function recordResult(r: ChatTestResult) {
  _results.push(r);
}

export function getResults() {
  return _results;
}

export function writeReport() {
  const dir = CHAT_SCREENSHOTS;
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(
    path.join(dir, 'results.json'),
    JSON.stringify(_results, null, 2)
  );

  // Markdown report
  let md = '# Chat Test Report\n\n';
  md += `Generated: ${new Date().toISOString()}\n\n`;
  md += `Total: ${_results.length} | Passed: ${_results.filter(r => r.passed).length} | Failed: ${_results.filter(r => !r.passed).length}\n\n`;
  md += '---\n\n';

  const byCategory: Record<string, ChatTestResult[]> = {};
  for (const r of _results) {
    if (!byCategory[r.category]) byCategory[r.category] = [];
    byCategory[r.category].push(r);
  }

  for (const [cat, results] of Object.entries(byCategory)) {
    md += `## ${cat}\n\n`;
    for (const r of results) {
      const status = r.passed ? '✓' : '✗';
      md += `### ${status} ${r.testId}: ${r.name}\n\n`;
      md += `**Duration:** ${r.duration_ms}ms\n\n`;
      md += `**Response:** ${r.responseText.slice(0, 300)}${r.responseText.length > 300 ? '...' : ''}\n\n`;
      md += `**Assertions:**\n`;
      for (const a of r.assertions) {
        md += `- ${a.passed ? '✓' : '✗'} ${a.name}${a.actual ? ` (got: "${a.actual.slice(0, 80)}")` : ''}\n`;
      }
      md += `\n![${r.testId}](./${r.screenshot})\n\n---\n\n`;
    }
  }

  fs.writeFileSync(path.join(dir, 'report.md'), md);
}

export interface AssertionResult {
  name: string;
  passed: boolean;
  actual?: string;
  expected?: string;
}

/**
 * Send a chat message and wait for the response to complete.
 */
export async function sendChatMessage(page: Page, message: string, waitMs = 18000): Promise<string> {
  const input = page.locator('textarea, input[type="text"]').first();
  await input.fill(message);
  await input.press('Enter');
  await page.waitForTimeout(waitMs);
  // Get the body text — response is in there somewhere
  return (await page.textContent('body')) ?? '';
}

/**
 * Run a single chat test with assertions and recording.
 */
export async function runChatTest(
  page: Page,
  testId: string,
  testName: string,
  category: string,
  query: string,
  assertions: { name: string; check: (body: string) => boolean; expected?: string }[]
): Promise<void> {
  const start = Date.now();

  // Reset chat
  await page.goto('/chat');
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1000);

  // Send query
  const responseText = await sendChatMessage(page, query);

  // Take screenshot
  const screenshotName = `${testId}.png`;
  const screenshotPath = path.join(CHAT_SCREENSHOTS, screenshotName);
  fs.mkdirSync(CHAT_SCREENSHOTS, { recursive: true });
  await page.screenshot({ path: screenshotPath, fullPage: true });

  // Run assertions
  const results: AssertionResult[] = [];
  for (const a of assertions) {
    const passed = a.check(responseText);
    results.push({
      name: a.name,
      passed,
      actual: passed ? undefined : responseText.slice(0, 200),
      expected: a.expected,
    });
  }

  const allPassed = results.every(r => r.passed);

  recordResult({
    testId,
    name: testName,
    category,
    passed: allPassed,
    assertions: results,
    responseText: responseText.slice(0, 500),
    screenshot: screenshotName,
    duration_ms: Date.now() - start,
  });
}

/** Helper: case-insensitive contains */
export const contains = (text: string) => (body: string) =>
  body.toLowerCase().includes(text.toLowerCase());

/** Helper: any of these substrings */
export const containsAny = (texts: string[]) => (body: string) =>
  texts.some(t => body.toLowerCase().includes(t.toLowerCase()));

/** Helper: all of these substrings */
export const containsAll = (texts: string[]) => (body: string) =>
  texts.every(t => body.toLowerCase().includes(t.toLowerCase()));

/** Helper: NOT contains */
export const notContains = (text: string) => (body: string) =>
  !body.toLowerCase().includes(text.toLowerCase());
