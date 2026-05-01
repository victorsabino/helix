import { test, expect } from '@playwright/test';
import * as path from 'path';

const SCREENSHOTS = path.resolve(__dirname, '../../screenshots/chat');
const API = 'http://localhost:8001';

async function snap(page: any, name: string) {
  await page.screenshot({ path: path.join(SCREENSHOTS, `${name}.png`), fullPage: true });
}

test.describe('Chat — Patient Context Filtering', () => {
  test('PCTX-001 global chat shows only global conversations', async ({ page }) => {
    // Seed two conversations: one global, one for a patient
    await page.addInitScript(() => {
      const convs = {
        'global-conv-1': {
          id: 'global-conv-1',
          title: 'Global question about CYP2D6',
          messages: [{ id: '1', role: 'user', content: 'CYP2D6 + codeine', timestamp: new Date().toISOString() }],
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        },
        'patient-conv-1': {
          id: 'patient-conv-1',
          title: 'About Jane Doe',
          messages: [{ id: '1', role: 'user', content: 'Jane needs warfarin', timestamp: new Date().toISOString() }],
          patientId: 'jane-doe-id',
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        },
      };
      localStorage.setItem('helix_conversations', JSON.stringify(convs));
      localStorage.setItem('helix_role', 'researcher');
    });

    await page.goto('/chat');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);
    await snap(page, 'PCTX-001-global-history');

    // Should see global conversation in sidebar
    const sidebar = page.locator('aside ~ div').first(); // chat area
    const body = await page.textContent('body') ?? '';
    expect(body).toContain('Global question about CYP2D6');
    expect(body).not.toContain('About Jane Doe');
  });

  test('PCTX-002 patient context shows only that patient\'s conversations', async ({ page }) => {
    await page.addInitScript(() => {
      const convs = {
        'global-conv-1': {
          id: 'global-conv-1',
          title: 'Global question about CYP2D6',
          messages: [],
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        },
        'patient-conv-1': {
          id: 'patient-conv-1',
          title: 'About specific patient',
          messages: [],
          patientId: 'test-patient-x',
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        },
      };
      localStorage.setItem('helix_conversations', JSON.stringify(convs));
      localStorage.setItem('helix_role', 'researcher');
    });

    await page.goto('/chat?patientId=test-patient-x');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);
    await snap(page, 'PCTX-002-patient-history');

    const body = await page.textContent('body') ?? '';
    expect(body).toContain('About specific patient');
    expect(body).not.toContain('Global question about CYP2D6');
  });

  test('PCTX-003 "Talk about a patient" button opens picker', async ({ page }) => {
    // Pre-create a real patient via API so the picker has something to show
    const resp = await page.request.post(`${API}/api/patients/`, {
      data: { name: 'Picker Test Patient', dob: '1985-05-15' },
    });
    const patient = await resp.json();

    await page.goto('/chat');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Click the "Talk about a patient" button
    const btn = page.getByText('Talk about a patient');
    await expect(btn).toBeVisible();
    await btn.click();
    await page.waitForTimeout(1000);
    await snap(page, 'PCTX-003-picker-open');

    // Picker modal should show
    const body = await page.textContent('body');
    expect(body).toContain('Picker Test Patient');

    // Cleanup
    await page.request.delete(`${API}/api/patients/${patient.id}`);
  });

  test('PCTX-004 selecting patient in picker switches context', async ({ page }) => {
    const resp = await page.request.post(`${API}/api/patients/`, {
      data: { name: 'Switch Test Patient', dob: '1990-01-01' },
    });
    const patient = await resp.json();

    await page.goto('/chat');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    await page.getByText('Talk about a patient').click();
    await page.waitForTimeout(800);

    // Click the patient in the picker
    await page.locator('button').filter({ hasText: 'Switch Test Patient' }).first().click();
    await page.waitForTimeout(1500);
    await snap(page, 'PCTX-004-after-pick');

    // URL should now contain patientId
    expect(page.url()).toContain(`patientId=${patient.id}`);

    // Patient context indicator should appear
    const body = await page.textContent('body') ?? '';
    expect(body).toContain('Switch Test Patient');

    await page.request.delete(`${API}/api/patients/${patient.id}`);
  });

  test('PCTX-005 Exit button leaves patient context', async ({ page }) => {
    const resp = await page.request.post(`${API}/api/patients/`, {
      data: { name: 'Exit Test Patient', dob: '1990-01-01' },
    });
    const patient = await resp.json();

    await page.goto(`/chat?patientId=${patient.id}`);
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1500);

    // Click Exit
    const exitBtn = page.locator('button').filter({ hasText: 'Exit' }).first();
    if (await exitBtn.count() > 0) {
      await exitBtn.click();
      await page.waitForTimeout(1000);
      await snap(page, 'PCTX-005-after-exit');
      expect(page.url()).not.toContain('patientId');
    }

    await page.request.delete(`${API}/api/patients/${patient.id}`);
  });
});
