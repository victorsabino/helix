import { test, expect } from '@playwright/test';
import { waitFor } from '../helpers/fixtures';

const ALL_PAGES = [
  '/chat', '/patients', '/new', '/projects', '/analyses',
  '/molecules', '/targets', '/compare', '/similarity', '/designer',
];

test.describe('Zero Errors Sweep', () => {
  for (const route of ALL_PAGES) {
    test(`no 404s on ${route}`, async ({ page }) => {
      const notFounds: string[] = [];
      page.on('response', resp => {
        if (resp.status() === 404 && !resp.url().includes('favicon')) {
          notFounds.push(resp.url());
        }
      });
      await page.goto(route);
      await waitFor(page, 2000);
      expect(notFounds).toHaveLength(0);
    });
  }

  test('no unhandled JS exceptions across all pages', async ({ page }) => {
    const exceptions: string[] = [];
    page.on('pageerror', err => {
      exceptions.push(`${err.name}: ${err.message}`);
    });

    for (const route of ALL_PAGES) {
      await page.goto(route);
      await waitFor(page, 1000);
    }

    expect(exceptions).toHaveLength(0);
  });
});
