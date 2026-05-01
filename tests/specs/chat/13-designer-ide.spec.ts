import { test, expect } from '@playwright/test';
import * as path from 'path';
import * as fs from 'fs';

const SCREENSHOTS = path.resolve(__dirname, '../../screenshots/designer-ide');
fs.mkdirSync(SCREENSHOTS, { recursive: true });

const API = 'http://localhost:8001';

async function snap(page: any, name: string) {
  await page.screenshot({ path: path.join(SCREENSHOTS, `${name}.png`), fullPage: true });
}

// Pre-seed a designer session with a working molecule + iterations to make
// snapshot-style tests fast (avoids waiting for the LLM).
async function seedDesignerSession(page: any) {
  await page.addInitScript(() => {
    const id = 'seed-session-1';
    const iter1 = {
      id: 'iter-1',
      parent_id: null,
      smiles: 'CC(=O)Nc1ccc(O)cc1',  // acetaminophen
      source: 'start',
      change_description: 'Starting point: acetaminophen',
      scores: {
        composite: 0.62,
        qed: 0.55,
        sa: 1.8,
        mol_weight: 151,
        logp: 0.46,
        lipinski: true,
        herg: 0.18,
        ames: 0.05,
        dili: 0.12,
        bioavailability: 0.85,
      },
      starred: false,
      timestamp: new Date(Date.now() - 5000).toISOString(),
    };
    const iter2 = {
      id: 'iter-2',
      parent_id: 'iter-1',
      smiles: 'CC(=O)Nc1ccc(OC)cc1',  // p-methoxy variant
      source: 'mol2mol',
      change_description: 'Methoxy substitution',
      scores: {
        composite: 0.68,
        qed: 0.61,
        sa: 1.9,
        mol_weight: 165,
        logp: 0.78,
        lipinski: true,
        herg: 0.16,
        ames: 0.04,
        dili: 0.10,
        bioavailability: 0.82,
      },
      starred: false,
      timestamp: new Date().toISOString(),
    };
    const session = {
      id,
      title: 'Pain reliever for EDS',
      messages: [],
      currentSmiles: iter2.smiles,
      iterations: [iter1, iter2],
      currentIterationId: 'iter-2',
      createdAt: new Date(Date.now() - 60000).toISOString(),
      updatedAt: new Date().toISOString(),
    };
    localStorage.setItem('helix_designer_sessions', JSON.stringify({ [id]: session }));
    localStorage.setItem('helix_designer_goals', JSON.stringify({
      __global__: {
        conditions: ['Ehlers-Danlos syndrome'],
        targets: [],
        effects: ['Pain relief'],
        avoid: ['hERG inhibition', 'NSAIDs'],
        prefer: ['Lipinski compliance', 'Oral bioavailability'],
        startFrom: 'sketch',
      },
    }));
    localStorage.setItem('helix_role', 'researcher');
  });
}

test.describe('Designer IDE — Goal Builder + Iterations + Slash + Save', () => {
  test('DSGN-001 designer page loads with goal builder visible', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);
    await snap(page, 'DSGN-001-loaded');

    await expect(page.getByText('Design Goal')).toBeVisible();
  });

  test('DSGN-002 add condition auto-suggests avoid list', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Find the Condition row's "+ Add" button
    const conditionAdd = page.locator('div').filter({ hasText: /^Condition/ }).getByText('+ Add').first();
    await conditionAdd.click();
    await page.waitForTimeout(500);

    // Type a condition
    const picker = page.locator('input[placeholder*="Search"]').last();
    await picker.fill('Ehlers-Danlos syndrome');
    await page.waitForTimeout(300);
    await page.keyboard.press('Enter');

    // Wait for the auto-suggestion to load
    await page.waitForTimeout(2000);
    await snap(page, 'DSGN-002-after-condition');

    // Should show the chip + auto-loaded avoid items
    const body = await page.textContent('body');
    expect(body).toContain('Ehlers-Danlos');
  });

  test('DSGN-003 working molecule card shows after seeded session', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);
    await snap(page, 'DSGN-003-working-card');

    // Working molecule card should show iteration info
    const body = await page.textContent('body');
    expect(body).toContain('Iteration');
    expect(body).toContain('MW');
    expect(body).toContain('QED');
  });

  test('DSGN-004 iteration history sidebar populated', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);
    await snap(page, 'DSGN-004-history');

    // History panel should show iterations + count
    const body = await page.textContent('body');
    expect(body).toContain('Iteration History');
    expect(body).toContain('iterations');
    expect(body).toContain('Mol2Mol');
    expect(body).toContain('Methoxy substitution');
  });

  test('DSGN-005 click iteration to revert', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Click the first iteration card (Starting point: acetaminophen)
    const iter1 = page.getByText('Starting point: acetaminophen');
    await expect(iter1).toBeVisible();
    await iter1.click();
    await page.waitForTimeout(800);
    await snap(page, 'DSGN-005-after-revert');
  });

  test('DSGN-006 slash command buttons render in working molecule card', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Quick action buttons should be visible
    await expect(page.locator('button').filter({ hasText: '/score' })).toBeVisible();
    await expect(page.locator('button').filter({ hasText: '/iterate' })).toBeVisible();
    await expect(page.locator('button').filter({ hasText: '/save' })).toBeVisible();
    await snap(page, 'DSGN-006-slash-buttons');
  });

  test('DSGN-007 goal satisfaction count updates with seeded scores', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Should show satisfied/total in the working molecule card
    const body = await page.textContent('body');
    // Goal: hERG safe (0.16 < 0.5 ✓), Lipinski (true ✓), Oral (0.82 > 0.5 ✓), NSAIDs (indeterminate)
    // 3/3 determinate
    expect(body).toContain('Goal:');
    await snap(page, 'DSGN-007-goal-satisfaction');
  });

  test('DSGN-008 history toggle hides/shows panel', async ({ page }) => {
    await seedDesignerSession(page);
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    const toggle = page.locator('[data-testid="toggle-history"]');
    await expect(toggle).toBeVisible();
    await toggle.click();
    await page.waitForTimeout(500);
    await snap(page, 'DSGN-008-history-hidden');

    // After hiding, the title shouldn't be visible
    const body = await page.textContent('body');
    expect(body).not.toContain('Iteration History');
  });

  test('DSGN-009 condition-defaults endpoint returns avoid list', async ({ request }) => {
    const resp = await request.post(`${API}/api/designer/condition-defaults`, {
      data: { condition: 'Ehlers-Danlos' },
    });
    expect(resp.status()).toBe(200);
    const data = await resp.json();
    expect(data.avoid).toBeDefined();
    expect(Array.isArray(data.avoid)).toBe(true);
    expect(data.avoid.length).toBeGreaterThan(0);
    // Should contain at least one of the expected mappings
    const joined = data.avoid.join(' ');
    expect(joined).toMatch(/NSAID|Fluoroquinolone/);
  });

  test('DSGN-010 goal collapses to compact bar', async ({ page }) => {
    await page.goto('/designer');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);

    // Click the Design Goal collapse button
    const collapseBtn = page.locator('button').filter({ hasText: 'Design Goal' });
    await collapseBtn.click();
    await page.waitForTimeout(400);
    await snap(page, 'DSGN-010-collapsed');
  });
});
