import { test, expect } from '@playwright/test';
import { TestRecorder, API } from '../../helpers/real-e2e';
import * as fs from 'fs';
import * as path from 'path';

const RESULTS_DIR = path.resolve(__dirname, '../../screenshots/real-e2e/api-endpoints');

test.describe('Real E2E: API Endpoint Verification', () => {
  test('verify all critical API responses', async ({ request }) => {
    fs.mkdirSync(RESULTS_DIR, { recursive: true });
    const results: Record<string, any> = {};

    // 1. Health
    const health = await request.get(`${API}/health`);
    results.health = { status: health.status(), ok: health.ok() };

    // 2. Pipeline list
    const pipeline = await request.get(`${API}/api/pipeline/`);
    const jobs = await pipeline.json();
    results.pipeline = {
      status: pipeline.status(),
      jobCount: jobs.length,
      completedJobs: jobs.filter((j: any) => j.status === 'completed').length,
      genes: [...new Set(jobs.map((j: any) => j.gene))],
    };

    // 3. Load a specific job (molecule data is in the list endpoint, not individual GET)
    const jobId = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';
    const specificJob = jobs.find((j: any) => j.id === jobId);
    results.specificJob = {
      status: specificJob ? 200 : 404,
      gene: specificJob?.gene,
      variant: specificJob?.variant,
      moleculeCount: specificJob?.results?.length ?? 0,
    };
    // Also load into backend memory for subsequent PDB test
    await request.get(`${API}/api/pipeline/${jobId}`);

    // 4. Protein PDB
    const pdb = await request.get(`${API}/api/proteins/${jobId}/pdb`);
    results.proteinPDB = {
      status: pdb.status(),
      contentType: pdb.headers()['content-type'],
      sizeBytes: (await pdb.body()).length,
    };

    // 5. Retrosynthesis
    const retro = await request.post(`${API}/api/retrosynthesis/analyze`, {
      data: { smiles: 'CC(=O)Nc1ccc(O)cc1' }, // acetaminophen
    });
    const retroData = await retro.json();
    results.retrosynthesis = {
      status: retro.status(),
      routeCount: retroData.routes?.length ?? 0,
      startingMaterials: retroData.starting_materials?.length ?? 0,
      firstRoute: retroData.routes?.[0] ?? null,
    };

    // 6. Chemical space projection
    const chemspace = await request.post(`${API}/api/chemspace/project`, {
      data: {
        smiles_list: ['CC(=O)Oc1ccccc1C(=O)O', 'CC(C)Cc1ccc(cc1)C(C)C(=O)O', 'OC(=O)c1ccccc1O', 'CC(=O)Nc1ccc(O)cc1', 'CN1C=NC2=C1C(=O)N(C(=O)N2C)C'],
        perplexity: 3,
      },
    });
    const csData = await chemspace.json();
    results.chemspace = {
      status: chemspace.status(),
      pointCount: csData.points?.length ?? 0,
    };

    // 7. Export SDF
    const sdf = await request.post(`${API}/api/export/sdf`, {
      data: { job_id: jobId },
    });
    results.exportSDF = {
      status: sdf.status(),
      sizeBytes: (await sdf.body()).length,
      hasPropertyTags: (await sdf.text()).includes('> <'),
    };

    // 8. Chat genes list
    const genes = await request.get(`${API}/api/chat/genes`);
    const genesData = await genes.json();
    results.chatGenes = {
      status: genes.status(),
      geneCount: Array.isArray(genesData) ? genesData.length : (genesData.genes?.length ?? 0),
    };

    // 9. Patients list
    const patients = await request.get(`${API}/api/patients/`);
    const patientsData = await patients.json();
    results.patients = {
      status: patients.status(),
      patientCount: Array.isArray(patientsData) ? patientsData.length : 0,
    };

    // Write results
    fs.writeFileSync(
      path.join(RESULTS_DIR, 'api-results.json'),
      JSON.stringify(results, null, 2)
    );

    // Write markdown report
    let md = '# API Endpoint Verification\n\n';
    for (const [name, data] of Object.entries(results)) {
      md += `## ${name}\n\`\`\`json\n${JSON.stringify(data, null, 2)}\n\`\`\`\n\n`;
    }
    fs.writeFileSync(path.join(RESULTS_DIR, 'api-report.md'), md);

    // Assertions
    expect(results.health.status).toBe(200);
    expect(results.pipeline.completedJobs).toBeGreaterThan(0);
    expect(results.specificJob.moleculeCount).toBeGreaterThan(0);
    expect(results.proteinPDB.status).toBe(200);
    expect(results.retrosynthesis.routeCount).toBeGreaterThan(0);
    expect(results.chemspace.pointCount).toBe(5);
    expect(results.exportSDF.hasPropertyTags).toBeTruthy();
  });
});
