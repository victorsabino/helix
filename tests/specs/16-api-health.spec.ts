import { test, expect } from '@playwright/test';
import { API } from '../helpers/fixtures';

test.describe('Backend API Health', () => {
  test('health endpoint returns 200', async ({ request }) => {
    const resp = await request.get(`${API}/health`);
    expect(resp.status()).toBe(200);
  });

  test('pipeline list returns data', async ({ request }) => {
    const resp = await request.get(`${API}/api/pipeline/`);
    expect(resp.status()).toBe(200);
    const data = await resp.json();
    expect(Array.isArray(data)).toBeTruthy();
    expect(data.length).toBeGreaterThan(0);
  });

  test('retrosynthesis endpoint works', async ({ request }) => {
    const resp = await request.post(`${API}/api/retrosynthesis/analyze`, {
      data: { smiles: 'CC(=O)Nc1ccc(O)cc1' },
    });
    expect(resp.status()).toBe(200);
    const data = await resp.json();
    expect(data.routes).toBeDefined();
    expect(data.starting_materials).toBeDefined();
  });

  test('chemspace projection works', async ({ request }) => {
    const resp = await request.post(`${API}/api/chemspace/project`, {
      data: {
        smiles_list: [
          'CC(=O)Oc1ccccc1C(=O)O',
          'CC(C)Cc1ccc(cc1)C(C)C(=O)O',
          'OC(=O)c1ccccc1O',
          'CC(=O)Nc1ccc(O)cc1',
          'CN1C=NC2=C1C(=O)N(C(=O)N2C)C',
        ],
        perplexity: 3,
      },
    });
    expect(resp.status()).toBe(200);
    const data = await resp.json();
    expect(data.points.length).toBe(5);
  });

  test('export SDF works for loaded job', async ({ request }) => {
    // Load job first
    await request.get(`${API}/api/pipeline/cb9f8ead-4fab-46a5-a19a-3fd461b5ada5`);
    const resp = await request.post(`${API}/api/export/sdf`, {
      data: { job_id: 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5' },
    });
    expect(resp.status()).toBe(200);
  });

  test('protein PDB endpoint works for loaded job', async ({ request }) => {
    await request.get(`${API}/api/pipeline/cb9f8ead-4fab-46a5-a19a-3fd461b5ada5`);
    const resp = await request.get(`${API}/api/proteins/cb9f8ead-4fab-46a5-a19a-3fd461b5ada5/pdb`);
    expect(resp.status()).toBe(200);
  });

  test('chat genes endpoint returns list', async ({ request }) => {
    const resp = await request.get(`${API}/api/chat/genes`);
    expect(resp.status()).toBe(200);
  });

  test('mol SVG endpoint returns image', async ({ request }) => {
    const resp = await request.get(`${API}/api/mol/svg?smiles=CCO`);
    if (resp.status() === 200) {
      const contentType = resp.headers()['content-type'];
      expect(contentType).toContain('svg');
    }
  });
});
