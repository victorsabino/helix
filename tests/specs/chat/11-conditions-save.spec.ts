import { test, expect } from '@playwright/test';

const API = 'http://localhost:8001';

test.describe('Conditions — Save from Chat', () => {
  let patientId: string;

  test.beforeAll(async ({ request }) => {
    // Create a fresh test patient
    const resp = await request.post(`${API}/api/patients/`, {
      data: { name: 'Test Conditions Patient', dob: '1990-01-01', mrn: 'TEST-COND-001' },
    });
    const patient = await resp.json();
    patientId = patient.id;
  });

  test.afterAll(async ({ request }) => {
    if (patientId) {
      await request.delete(`${API}/api/patients/${patientId}`);
    }
  });

  test('COND-001 manual add condition via API', async ({ request }) => {
    const resp = await request.post(`${API}/api/patients/${patientId}/conditions`, {
      data: { name: 'Cystic Fibrosis', notes: 'Diagnosed at age 2' },
    });
    expect(resp.status()).toBe(200);
    const cond = await resp.json();
    expect(cond.name).toBe('Cystic Fibrosis');
    expect(cond.confirmed).toBe(1); // manual = auto-confirmed
  });

  test('COND-002 chat with "I have X" auto-saves condition', async ({ request }) => {
    // Send chat with patient_id
    const chatResp = await request.post(`${API}/api/chat/v3/stream`, {
      data: {
        message: 'I have Marfan syndrome',
        patient_id: patientId,
        conversation_id: 'test-cond-save',
      },
      timeout: 60000,
    });
    expect(chatResp.status()).toBe(200);

    // Read the SSE stream to completion
    const text = await chatResp.text();
    expect(text).toContain('Disease Lookup');
    expect(text).toContain('Save to Profile');

    // Verify the condition was saved
    const condsResp = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const conds = await condsResp.json();
    const marfan = conds.find((c: any) => c.name.toLowerCase().includes('marfan'));
    expect(marfan).toBeDefined();
    expect(marfan.source).toBe('chat');
    expect(marfan.confirmed).toBe(0); // chat-detected = pending
  });

  test('COND-003 chat without "I have" does NOT auto-save', async ({ request }) => {
    const chatResp = await request.post(`${API}/api/chat/v3/stream`, {
      data: {
        message: 'What is hemophilia?',
        patient_id: patientId,
        conversation_id: 'test-cond-no-save',
      },
      timeout: 60000,
    });
    expect(chatResp.status()).toBe(200);
    await chatResp.text();

    const condsResp = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const conds = await condsResp.json();
    const hemo = conds.find((c: any) => c.name.toLowerCase().includes('hemophilia'));
    expect(hemo).toBeUndefined(); // should NOT have been saved
  });

  test('COND-004 chat without patient_id does not save anywhere', async ({ request }) => {
    const before = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const beforeConds = await before.json();
    const beforeCount = beforeConds.length;

    const chatResp = await request.post(`${API}/api/chat/v3/stream`, {
      data: {
        message: 'I have Wilson disease',
        // no patient_id
        conversation_id: 'test-cond-no-patient',
      },
      timeout: 60000,
    });
    expect(chatResp.status()).toBe(200);
    await chatResp.text();

    const after = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const afterConds = await after.json();
    expect(afterConds.length).toBe(beforeCount); // unchanged
  });

  test('COND-005 confirm a pending condition', async ({ request }) => {
    const condsResp = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const conds = await condsResp.json();
    const pending = conds.find((c: any) => c.confirmed === 0);
    if (!pending) {
      test.skip();
      return;
    }
    const resp = await request.put(`${API}/api/patients/${patientId}/conditions/${pending.id}/confirm`);
    expect(resp.status()).toBe(200);
    const updated = await resp.json();
    expect(updated.confirmed).toBe(1);
  });

  test('COND-006 deduplication: same condition not saved twice', async ({ request }) => {
    // Send the same disease again
    await request.post(`${API}/api/chat/v3/stream`, {
      data: {
        message: 'I have Marfan syndrome (again)',
        patient_id: patientId,
        conversation_id: 'test-cond-dup',
      },
      timeout: 60000,
    });

    const condsResp = await request.get(`${API}/api/patients/${patientId}/conditions`);
    const conds = await condsResp.json();
    const marfanCount = conds.filter((c: any) => c.name.toLowerCase().includes('marfan')).length;
    expect(marfanCount).toBe(1); // not duplicated
  });
});
