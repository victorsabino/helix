import { test, expect } from '@playwright/test';
test('benchmark lab loads and renders', async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  // Pre-set onboarding-completed flag so the global tour modal doesn't block clicks
  await page.addInitScript(() => {
    window.localStorage.setItem('onboarding-completed', 'true');
    window.localStorage.setItem('hasSeenOnboarding', 'true');
  });
  await page.goto('http://localhost:5173/benchmark-lab');
  await expect(page.getByTestId('benchmark-lab')).toBeVisible({ timeout: 10000 });
  await expect(page.getByTestId('platform-version')).not.toBeEmpty();
  await expect(page.getByTestId('gaps-panel')).toBeVisible();
  await expect(page.getByTestId('runs-panel')).toBeVisible();
  await expect(page.getByTestId('versions-panel')).toBeVisible();
  // Dismiss onboarding tour if it's still up
  const tour = page.locator('[aria-labelledby="onboarding-title"]');
  if (await tour.isVisible().catch(() => false)) {
    // Try closing — onboarding tour usually has a Skip/Close button
    const skip = page.getByRole('button', { name: /skip|close|done|×|✕/i }).first();
    if (await skip.isVisible().catch(() => false)) await skip.click();
  }
  // Force-dismiss by removing from DOM if still present
  await page.evaluate(() => {
    document.querySelectorAll('[aria-labelledby="onboarding-title"]').forEach((el) => el.remove());
  });
  const firstRow = page.locator('[data-testid^="run-row-"]').first();
  await firstRow.click();
  await expect(page.getByTestId('run-detail-panel')).toBeVisible();
  await page.getByTestId('settings-btn').click();
  await expect(page.getByTestId('settings-modal')).toBeVisible();
  await expect(page.getByTestId('settings-max-iters')).toBeVisible();
  await expect(page.getByTestId('generate-plan-btn')).toBeVisible();
  await expect(page.getByTestId('run-suite-btn')).toBeVisible();
  console.log('CONSOLE_ERRORS_COUNT=' + consoleErrors.length);
  if (consoleErrors.length > 0) console.log('ERRORS=' + JSON.stringify(consoleErrors));
  expect(consoleErrors).toEqual([]);
});
