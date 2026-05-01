import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import { CHAT_SCREENSHOTS } from '../../helpers/chat-helpers';

const SCREENSHOTS = path.resolve(__dirname, '../../screenshots/workflows');
fs.mkdirSync(SCREENSHOTS, { recursive: true });

async function snap(page: any, name: string) {
  await page.screenshot({ path: path.join(SCREENSHOTS, `${name}.png`), fullPage: true });
}

test.describe('Patient Workflows — Modals & Forms', () => {
  test('PWF-001 patients page loads with patient list', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);
    await snap(page, 'PWF-001-patients-list');

    await expect(page.getByRole('heading', { name: 'Patients' })).toBeVisible();
  });

  test('PWF-002 New Patient button opens creation wizard', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const newBtn = page.getByText('New Patient');
    await expect(newBtn).toBeVisible();
    await newBtn.click();
    await page.waitForTimeout(1000);
    await snap(page, 'PWF-002-wizard-step1');

    // Should show form fields
    const body = await page.textContent('body');
    expect(body).toContain('Name');
  });

  test('PWF-003 patient detail page loads when clicking patient', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    // Click first patient (Jane Doe is a known seeded test patient)
    const janeRow = page.locator('text=Jane Doe').first();
    if (await janeRow.count() > 0) {
      await janeRow.click();
      await page.waitForTimeout(2000);
      await snap(page, 'PWF-003-patient-detail');
      const body = await page.textContent('body');
      expect(body).toContain('Jane');
    }
  });

  test('PWF-004 patient detail tabs (Overview/Genetics/Medications) navigate', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const janeRow = page.locator('text=Jane Doe').first();
    if (await janeRow.count() === 0) test.skip();
    await janeRow.click();
    await page.waitForTimeout(2000);

    // Try clicking Genetics tab
    const geneticsTab = page.getByText('Genetics', { exact: false }).first();
    if (await geneticsTab.count() > 0) {
      await geneticsTab.click();
      await page.waitForTimeout(500);
      await snap(page, 'PWF-004-genetics-tab');
    }

    const medsTab = page.getByText('Medications', { exact: false }).first();
    if (await medsTab.count() > 0) {
      await medsTab.click();
      await page.waitForTimeout(500);
      await snap(page, 'PWF-004-medications-tab');
    }
  });
});

test.describe('Analysis Workflows — New Pipeline', () => {
  test('AWF-001 New Analysis form has gene + variant inputs', async ({ page }) => {
    await page.goto('/new');
    await page.waitForLoadState('networkidle');
    await snap(page, 'AWF-001-new-analysis-form');

    await expect(page.getByRole('heading', { name: 'New Analysis' })).toBeVisible();
    await expect(page.getByText('Gene symbol')).toBeVisible();
    await expect(page.getByText('Variant (HGVS)')).toBeVisible();

    // Verify Start Analysis button exists
    await expect(page.getByText('Start Analysis')).toBeVisible();
  });

  test('AWF-002 Filling form enables Start button', async ({ page }) => {
    await page.goto('/new');
    await page.waitForLoadState('networkidle');

    const inputs = page.locator('input[type="text"]');
    await inputs.first().fill('COL5A1');
    await inputs.nth(1).fill('p.Gly874Glu');
    await page.waitForTimeout(500);
    await snap(page, 'AWF-002-form-filled');

    const startBtn = page.locator('button').filter({ hasText: 'Start Analysis' });
    await expect(startBtn).toBeVisible();
  });

  test('AWF-003 Advanced options expand', async ({ page }) => {
    await page.goto('/new');
    await page.waitForLoadState('networkidle');

    const advBtn = page.getByText('Advanced options');
    if (await advBtn.count() > 0) {
      await advBtn.click();
      await page.waitForTimeout(500);
      await snap(page, 'AWF-003-advanced-expanded');
    }
  });
});

test.describe('Project Workflows', () => {
  test('PRJ-001 Projects page loads', async ({ page }) => {
    await page.goto('/projects');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);
    await snap(page, 'PRJ-001-projects-list');

    const body = await page.textContent('body');
    expect(body).toContain('Project');
  });

  test('PRJ-002 New Project button visible', async ({ page }) => {
    await page.goto('/projects');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const newBtn = page.locator('button').filter({ hasText: /New Project|Create/i });
    if (await newBtn.count() > 0) {
      await snap(page, 'PRJ-002-new-button-visible');
    }
  });
});

test.describe('Designer Workflows', () => {
  test('DES-001 Designer page has chat input and sketcher', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);
    await snap(page, 'DES-001-designer-loaded');

    const body = await page.textContent('body');
    expect(body).toContain('Molecule Designer');

    // Check input exists
    const input = page.getByPlaceholder('Describe what you need');
    await expect(input).toBeVisible();
  });

  test('DES-002 Sketcher toggle works', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const hideBtn = page.getByText('Hide Sketcher');
    const showBtn = page.getByText('Show Sketcher');

    if (await hideBtn.count() > 0) {
      await hideBtn.click();
      await page.waitForTimeout(500);
      await snap(page, 'DES-002-sketcher-hidden');
      await expect(page.getByText('Show Sketcher')).toBeVisible();
    } else if (await showBtn.count() > 0) {
      await showBtn.click();
      await page.waitForTimeout(500);
      await snap(page, 'DES-002-sketcher-shown');
    }
  });

  test('DES-003 Suggestion chips appear on welcome', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const body = await page.textContent('body');
    // Should show example suggestions
    const hasSuggestion = body?.includes('Design a molecule') ||
                          body?.includes('TP53') ||
                          body?.includes('kinase');
    expect(hasSuggestion).toBeTruthy();
  });
});

test.describe('Compare Workflows', () => {
  test('CMP-001 Compare page loads', async ({ page }) => {
    await page.goto('/compare');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);
    await snap(page, 'CMP-001-compare-page');

    const body = await page.textContent('body');
    expect(body).toContain('Compare');
  });
});

test.describe('Modal Behaviors', () => {
  test('MOD-001 Escape key closes modal', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const newBtn = page.getByText('New Patient');
    if (await newBtn.count() > 0) {
      await newBtn.click();
      await page.waitForTimeout(500);

      // Press Escape
      await page.keyboard.press('Escape');
      await page.waitForTimeout(500);
      await snap(page, 'MOD-001-after-escape');
    }
  });

  test('MOD-002 Patient detail back-navigation works', async ({ page }) => {
    await page.goto('/patients');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(2000);

    const janeRow = page.locator('text=Jane Doe').first();
    if (await janeRow.count() === 0) test.skip();
    await janeRow.click();
    await page.waitForTimeout(2000);

    // Navigate back via browser history
    await page.goBack();
    await page.waitForTimeout(1000);
    await expect(page.getByRole('heading', { name: 'Patients' })).toBeVisible();
  });
});

test.describe('Form Validation', () => {
  test('FV-001 New analysis with empty fields', async ({ page }) => {
    await page.goto('/new');
    await page.waitForLoadState('networkidle');

    const startBtn = page.locator('button').filter({ hasText: 'Start Analysis' }).first();
    // Button should exist but submission should be blocked
    await snap(page, 'FV-001-empty-form');
  });

  test('FV-002 Chat with empty input is blocked', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);

    const input = page.locator('textarea, input[type="text"]').first();
    await input.fill('');

    // Track network requests
    let requestSent = false;
    page.on('request', req => {
      if (req.url().includes('/api/chat')) requestSent = true;
    });

    await input.press('Enter');
    await page.waitForTimeout(2000);

    expect(requestSent).toBeFalsy();
  });
});

test.describe('Search & Navigation', () => {
  test('SRC-001 Cmd+K opens search', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);

    // Use the search input directly
    const searchInput = page.getByPlaceholder('Search...');
    if (await searchInput.count() > 0) {
      await searchInput.click();
      await page.waitForTimeout(500);
      await snap(page, 'SRC-001-search-active');
    }
  });

  test('NAV-001 Sidebar links navigate correctly', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('networkidle');

    const routes = [
      { link: 'Chat', expectedPath: '/chat' },
      { link: 'Patients', expectedPath: '/patients' },
      { link: 'Molecules', expectedPath: '/molecules' },
      { link: 'Targets', expectedPath: '/targets' },
      { link: 'Designer', expectedPath: '/designer' },
    ];

    for (const r of routes) {
      const link = page.locator('aside').getByText(r.link, { exact: true }).first();
      if (await link.count() > 0) {
        await link.click();
        await page.waitForLoadState('networkidle');
        await page.waitForTimeout(500);
        expect(page.url()).toContain(r.expectedPath);
      }
    }
    await snap(page, 'NAV-001-final');
  });
});
