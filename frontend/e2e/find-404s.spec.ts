import { test } from '@playwright/test';

const pages = ['/chat', '/analyses', '/molecules', '/targets', '/patients', '/projects', '/new', '/similarity', '/designer'];

for (const p of pages) {
  test(`check 404s on ${p}`, async ({ page }) => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error') errors.push(msg.text());
    });
    page.on('response', resp => {
      if (resp.status() === 404) errors.push(`404: ${resp.url()}`);
    });

    await page.goto(p);
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    if (errors.length > 0) {
      console.log(`\n=== ${p} ===`);
      errors.forEach(e => console.log(`  ${e}`));
    }
  });
}
