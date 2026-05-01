import { test, expect } from '@playwright/test';
import * as path from 'path';
import * as fs from 'fs';

const RESPONSIVE = path.resolve(__dirname, '../../screenshots/responsive');
fs.mkdirSync(RESPONSIVE, { recursive: true });

const VIEWPORTS = [
  { name: 'mobile-iphone-se', width: 375, height: 667 },
  { name: 'mobile-iphone-14-pro', width: 393, height: 852 },
  { name: 'tablet-ipad-mini', width: 768, height: 1024 },
  { name: 'tablet-ipad-pro', width: 1024, height: 1366 },
  { name: 'laptop-13', width: 1280, height: 800 },
  { name: 'desktop-1440', width: 1440, height: 900 },
  { name: 'desktop-4k', width: 1920, height: 1080 },
];

const ROUTES = [
  { path: '/chat', name: 'chat' },
  { path: '/patients', name: 'patients' },
  { path: '/new', name: 'new-analysis' },
  { path: '/molecules', name: 'molecules' },
  { path: '/targets', name: 'targets' },
  { path: '/projects', name: 'projects' },
  { path: '/compare', name: 'compare' },
  { path: '/similarity', name: 'similarity' },
  { path: '/designer', name: 'designer' },
];

async function snap(page: any, viewport: string, route: string) {
  await page.screenshot({
    path: path.join(RESPONSIVE, `${viewport}__${route}.png`),
    fullPage: true,
  });
}

test.describe('Responsive — All Pages × Viewports', () => {
  for (const vp of VIEWPORTS) {
    test.describe(`${vp.name} (${vp.width}×${vp.height})`, () => {
      test.use({ viewport: { width: vp.width, height: vp.height } });

      for (const route of ROUTES) {
        test(`${route.name} renders`, async ({ page }) => {
          // Track horizontal overflow (a sign of responsive issues)
          let hasHorizontalScroll = false;

          await page.goto(route.path);
          await page.waitForLoadState('networkidle');
          await page.waitForTimeout(1500);

          hasHorizontalScroll = await page.evaluate(() => {
            return document.documentElement.scrollWidth > document.documentElement.clientWidth + 5;
          });

          await snap(page, vp.name, route.name);

          // Record issues
          const body = await page.textContent('body');
          const empty = !body || body.trim().length < 30;

          if (empty || hasHorizontalScroll) {
            console.log(`[${vp.name} ${route.name}] empty=${empty} hScroll=${hasHorizontalScroll}`);
          }

          // Don't fail on horizontal scroll yet — we want to find them all
        });
      }
    });
  }
});
