import { type Page } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';

export const API = 'http://localhost:8001';
export const APP = 'http://localhost:5173';
export const RESULTS_DIR = path.resolve(__dirname, '../screenshots/real-e2e');

interface StepResult {
  step: string;
  screenshot: string;
  timestamp: string;
  notes: string;
  data?: Record<string, any>;
}

/**
 * TestRecorder — captures screenshots + metadata at each step,
 * then writes a JSON manifest that can be fed to Claude for review.
 */
export class TestRecorder {
  private steps: StepResult[] = [];
  private testName: string;
  private dir: string;

  constructor(testName: string) {
    this.testName = testName;
    this.dir = path.join(RESULTS_DIR, testName);
    fs.mkdirSync(this.dir, { recursive: true });
  }

  async capture(page: Page, step: string, notes: string, data?: Record<string, any>) {
    const idx = String(this.steps.length + 1).padStart(2, '0');
    const filename = `${idx}-${step.replace(/[^a-z0-9]/gi, '-').toLowerCase()}.png`;
    const filepath = path.join(this.dir, filename);

    await page.screenshot({ path: filepath, fullPage: true });

    this.steps.push({
      step,
      screenshot: filename,
      timestamp: new Date().toISOString(),
      notes,
      data,
    });
  }

  /** Write the manifest JSON — this is what gets fed to Claude for review */
  finish(summary: string) {
    const manifest = {
      test: this.testName,
      summary,
      completed: new Date().toISOString(),
      totalSteps: this.steps.length,
      steps: this.steps,
    };
    const manifestPath = path.join(this.dir, 'manifest.json');
    fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));

    // Also write a markdown report for human readability
    const md = this.generateMarkdown(summary);
    fs.writeFileSync(path.join(this.dir, 'report.md'), md);

    return manifestPath;
  }

  private generateMarkdown(summary: string): string {
    let md = `# Test Report: ${this.testName}\n\n`;
    md += `**Summary:** ${summary}\n\n`;
    md += `**Completed:** ${new Date().toISOString()}\n\n`;
    md += `**Steps:** ${this.steps.length}\n\n---\n\n`;

    for (const step of this.steps) {
      md += `## ${step.step}\n\n`;
      md += `${step.notes}\n\n`;
      md += `![${step.step}](./${step.screenshot})\n\n`;
      if (step.data) {
        md += `\`\`\`json\n${JSON.stringify(step.data, null, 2)}\n\`\`\`\n\n`;
      }
      md += `---\n\n`;
    }
    return md;
  }
}

/** Wait for network + extra time */
export async function wait(page: Page, ms = 1000) {
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(ms);
}

/** Extract text from a specific area of the page */
export async function getText(page: Page, selector: string): Promise<string> {
  const el = page.locator(selector);
  if (await el.count() > 0) return (await el.textContent()) ?? '';
  return '';
}
