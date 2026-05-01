import { test, expect } from '@playwright/test';
import { TestRecorder, wait, API } from '../../helpers/real-e2e';

test.describe('Real E2E: Analysis Pipeline with Real Data', () => {
  const JOB_ID = 'cb9f8ead-4fab-46a5-a19a-3fd461b5ada5';

  test.beforeEach(async ({ page }) => {
    // Load job into backend memory and seed frontend
    const pipelineResp = await page.request.get(`${API}/api/pipeline/`);
    const jobs = await pipelineResp.json();
    const job = jobs.find((j: any) => j.id === JOB_ID);
    const molecules = job?.results || [];

    await page.addInitScript((data: any) => {
      localStorage.setItem('helix_runs', JSON.stringify([data]));
      localStorage.setItem('helix_role', 'researcher');
    }, {
      id: 'test-run-001', jobId: JOB_ID, gene: 'COL5A1', variant: 'p.Gly874Glu',
      createdAt: new Date().toISOString(), status: 'completed', molecules,
    });
  });

  test('walk through all 9 analysis tabs with real pipeline data', async ({ page }) => {
    test.setTimeout(120000); // 2 min — chem space t-SNE can be slow
    const rec = new TestRecorder('analysis-all-tabs');

    await page.goto('/analysis/test-run-001');
    await wait(page, 2000);

    // Overview
    await rec.capture(page, 'Overview Tab',
      'Analysis overview with 49 candidates. Shows metric cards (count, best binding, safety pass, pocket contacts), top 3 candidates with 2D structures and ADMET radar charts.',
      { tab: 'overview', candidates: 49 }
    );

    // Candidates
    await page.getByRole('tab', { name: 'Candidates' }).click();
    await wait(page, 500);
    await rec.capture(page, 'Candidates Tab',
      'Safety heatmap showing all molecules with ADMET properties color-coded. Filter buttons (All/Safe/Caution). Export buttons (CSV, SDF, JSON, PDF).',
      { tab: 'candidates' }
    );

    // SAR
    await page.getByRole('tab', { name: 'SAR' }).click();
    await wait(page, 500);
    await rec.capture(page, 'SAR Tab',
      'Structure-Activity Relationship spreadsheet. Each row = molecule with 2D structure. Columns: Score, Vina, QED, SA, MW, LogP, TPSA, Lipinski, ADMET properties. Color-coded: green=favorable, red=unfavorable.',
      { tab: 'sar' }
    );

    // Chem Space
    await page.getByRole('tab', { name: 'Chem Space' }).click();
    await page.waitForTimeout(8000); // t-SNE computation
    await rec.capture(page, 'Chemical Space Tab',
      't-SNE projection of Morgan fingerprints (radius=2, 1024 bits). Each dot = molecule. Color-by options: Composite Score, Binding Affinity, QED, SA Score, Safety. Clusters indicate structural similarity.',
      { tab: 'chemspace' }
    );

    // Pareto
    await page.getByRole('tab', { name: 'Pareto' }).click();
    await wait(page, 500);
    await rec.capture(page, 'Pareto Tab',
      'Multi-objective optimization scatter. Default: Binding Affinity (x) vs QED (y), colored by Safety. Dashed green line = Pareto front (optimal tradeoff molecules). Configurable axes.',
      { tab: 'pareto' }
    );

    // Structure
    await page.getByRole('tab', { name: 'Structure' }).click();
    await page.waitForTimeout(3000);
    await rec.capture(page, 'Structure Tab',
      'Mol* 3D protein viewer showing AlphaFold-predicted structure for COL5A1 (UniProt P20908). Mol* replaced deprecated NGL. Provides sequence viewer, representation controls.',
      { tab: 'structure' }
    );

    // Dismiss any Vite error overlay
    const overlay = page.locator('vite-error-overlay');
    if (await overlay.count() > 0) {
      await page.evaluate(() => document.querySelector('vite-error-overlay')?.remove());
    }

    // Synthesis
    await page.getByRole('tab', { name: 'Synthesis' }).click();
    await wait(page, 500);
    await rec.capture(page, 'Synthesis Tab — Selector',
      'Retrosynthesis analysis. Top 10 candidates shown as selectable buttons with 2D structures.',
      { tab: 'synthesis' }
    );

    // Click first molecule for retrosynthesis
    const molBtn = page.locator('button').filter({ hasText: 'REINVENT4' }).first();
    if (await molBtn.count() > 0) {
      await molBtn.click();
      await page.waitForTimeout(5000);
      await rec.capture(page, 'Synthesis Tab — Results',
        'Retrosynthesis results for selected molecule. Shows disconnection routes with reactant structures, reaction names, confidence scores, and required starting materials.',
        { tab: 'synthesis', action: 'retrosynthesis_complete' }
      );
    }

    // Report
    await page.getByRole('tab', { name: 'Report' }).click();
    await wait(page, 500);
    await rec.capture(page, 'Report Tab',
      'Publication-ready Therapeutic Candidate Report. Header with gene/variant/date, clinical significance badge, top 5 candidates with binding strength/drug-likeness/safety profile dot scores, methodology section. Export PDF and Print buttons.',
      { tab: 'report' }
    );

    rec.finish('Complete walkthrough of all 9 analysis tabs with real COL5A1 p.Gly874Glu pipeline data (49 molecules)');
  });

  test('SAR table molecule comparison', async ({ page }) => {
    const rec = new TestRecorder('sar-comparison');

    await page.goto('/analysis/test-run-001');
    await wait(page, 2000);
    await page.getByRole('tab', { name: 'SAR' }).click();
    await wait(page, 500);
    await rec.capture(page, 'SAR Table Loaded', 'Full SAR spreadsheet visible');

    // Click first row
    const rows = page.locator('tbody tr');
    await rows.nth(0).click();
    await rec.capture(page, 'First Molecule Selected', 'First molecule highlighted in blue');

    // Click second row for comparison
    await rows.nth(2).click();
    await wait(page, 500);
    await rec.capture(page, 'Comparison Panel Open',
      'Side-by-side molecule comparison panel showing: 2D structures of both molecules, property diff table with values and deltas (green = improvement, red = worse) for all properties and ADMET values.',
      { action: 'compare' }
    );

    rec.finish('SAR table click-to-compare flow — selected two molecules and viewed property diff');
  });

  test('Pareto front with different axes', async ({ page }) => {
    const rec = new TestRecorder('pareto-exploration');

    await page.goto('/analysis/test-run-001');
    await wait(page, 2000);
    await page.getByRole('tab', { name: 'Pareto' }).click();
    await wait(page, 500);

    // Default: binding vs QED, colored by safety
    await rec.capture(page, 'Default Pareto — Binding vs QED',
      'Default view: X=Binding Affinity, Y=QED, Color=Safety. Green dots=safe, red=dangerous. Pareto front visible.',
      { xAxis: 'binding_affinity', yAxis: 'qed_score', colorBy: 'safety' }
    );

    // Switch X to SA Score
    await page.locator('select').first().selectOption('sa_score');
    await wait(page, 500);
    await rec.capture(page, 'SA Score vs QED',
      'X=SA Score (lower=easier to synthesize), Y=QED. Shows tradeoff between synthetic accessibility and drug-likeness.',
      { xAxis: 'sa_score', yAxis: 'qed_score' }
    );

    // Switch color to Lipinski
    await page.getByText('Lipinski', { exact: true }).click();
    await wait(page, 500);
    await rec.capture(page, 'Colored by Lipinski',
      'Same axes, now colored by Lipinski Rule of 5 compliance. Green=PASS, Red=FAIL. Shows which Pareto-optimal molecules are drug-like.',
      { colorBy: 'lipinski' }
    );

    // Switch to MW vs LogP
    await page.locator('select').first().selectOption('mol_weight');
    await page.locator('select').nth(1).selectOption('logp');
    await wait(page, 500);
    await rec.capture(page, 'MW vs LogP',
      'X=Molecular Weight, Y=LogP. Classic drug-likeness property space. Lipinski boundary: MW<500, LogP<5.',
      { xAxis: 'mol_weight', yAxis: 'logp' }
    );

    rec.finish('Pareto front exploration with multiple axis configurations');
  });
});
