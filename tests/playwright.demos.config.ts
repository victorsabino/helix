import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './demos',
  timeout: 120000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: 'http://localhost:5173',
    screenshot: 'on',
    trace: 'retain-on-failure',
    viewport: { width: 1440, height: 900 },
    video: 'on', // Record video of each demo
  },
  projects: [
    {
      name: 'chromium',
      use: { browserName: 'chromium' },
    },
  ],
  reporter: [['list']],
  outputDir: './demos/recordings',
});
