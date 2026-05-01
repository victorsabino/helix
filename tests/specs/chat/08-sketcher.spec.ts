import { test, expect } from '@playwright/test';
import * as path from 'path';

const SCREENSHOTS = path.resolve(__dirname, '../../screenshots/workflows');

test.describe('Designer Sketcher', () => {
  test('SKT-001 sketcher opens when Show Sketcher clicked', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    // Initially the sketcher should be collapsed
    const showBtn = page.getByText('Show Sketcher');
    await expect(showBtn).toBeVisible();
    await showBtn.click();
    await page.waitForTimeout(2000);

    // After clicking, button should change to "Hide Sketcher"
    await expect(page.getByText('Hide Sketcher')).toBeVisible();

    // Sketcher header should appear
    await expect(page.getByText('Molecule Sketcher')).toBeVisible();

    await page.screenshot({ path: path.join(SCREENSHOTS, 'SKT-001-sketcher-open.png'), fullPage: true });
  });

  test('SKT-002 JSME loads from CDN within 10s', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);

    // Open sketcher
    await page.getByText('Show Sketcher').click();
    await page.waitForTimeout(2000);

    // Wait for JSME to load — check window.JSApplet
    let jsmeReady = false;
    for (let i = 0; i < 20; i++) {
      jsmeReady = await page.evaluate(() => !!(window as any).JSApplet);
      if (jsmeReady) break;
      await page.waitForTimeout(500);
    }

    if (!jsmeReady) {
      // Check if there's an error message instead
      const body = await page.textContent('body');
      console.log('JSME not loaded. Body contains:', body?.includes('Sketcher unavailable') ? 'error state' : 'no error');
    }

    await page.screenshot({ path: path.join(SCREENSHOTS, 'SKT-002-jsme-loaded.png'), fullPage: true });
    expect(jsmeReady).toBeTruthy();
  });
});
