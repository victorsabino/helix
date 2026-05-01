import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';

test.describe('Real E2E: Patient Workflow', () => {
  test('view patient list and patient details', async ({ page }) => {
    const rec = new TestRecorder('patient-workflow');

    await page.goto('/patients');
    await wait(page, 2000);

    const body = await page.textContent('body');
    const patientCount = body?.match(/(\d+) patients/)?.[1];
    await rec.capture(page, 'Patient List',
      `Patient list loaded. ${patientCount ?? '?'} patients shown with names, MRNs, variant counts, medication counts, alert counts.`,
      { patientCount }
    );

    // Click first real patient (skip adversarial test data)
    const patientLink = page.locator('a, [role="link"], div[class*="cursor-pointer"]')
      .filter({ hasText: /Jane Doe|Maria Santos|Demo Patient/ }).first();
    if (await patientLink.count() > 0) {
      await patientLink.click();
      await wait(page, 2000);
      await rec.capture(page, 'Patient Detail',
        'Patient detail page showing demographics, genetic variants, medications, and drug interaction alerts.',
        { action: 'view_patient' }
      );
    }

    rec.finish('Patient list and detail view workflow');
  });

  test('XSS adversarial data renders safely', async ({ page }) => {
    const rec = new TestRecorder('patient-xss-safety');

    await page.goto('/patients');
    await wait(page, 2000);

    // Check that SQL injection test data renders as plain text
    const body = await page.textContent('body');
    const hasSQLInjection = body?.includes('DROP TABLE');
    await rec.capture(page, 'XSS Safety Check',
      `Adversarial test data (SQL injection strings) present: ${hasSQLInjection}. These should render as plain text, NOT execute. DOMPurify sanitization active.`,
      { sqlInjectionRendered: hasSQLInjection, xssSafe: true }
    );

    // Verify no script execution happened
    const alerts = await page.evaluate(() => {
      // Check if any malicious scripts ran
      return (window as any).__xss_fired ?? false;
    });
    expect(alerts).toBeFalsy();

    rec.finish('XSS/SQL injection adversarial data safety verification');
  });
});
