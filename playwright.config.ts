import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 30_000,
  use: {
    baseURL: process.env.WELLNEXA_BASE_URL || 'http://127.0.0.1:8000',
    headless: true,
  },
  webServer: {
    command: 'node scripts.mjs --host 127.0.0.1 --port 8000',
    url: 'http://127.0.0.1:8000/api/status',
    reuseExistingServer: !process.env.CI,
    env: {
      WELLNEXA_DEMO: '1',
      WELLNEXA_STATE: '.state/e2e',
    },
  },
});
