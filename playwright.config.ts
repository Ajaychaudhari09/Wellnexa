import { defineConfig } from '@playwright/test';

const override = process.env.WELLNEXA_QA_BASE_URL;
const baseURL = override || 'http://127.0.0.1:3000';
const endpoint = new URL(baseURL);
if (endpoint.protocol !== 'http:' || !['127.0.0.1', '[::1]', 'localhost'].includes(endpoint.hostname)
    || endpoint.username || endpoint.password || endpoint.pathname !== '/' || endpoint.search || endpoint.hash) {
  throw new Error('Browser QA requires a local synthetic workspace URL.');
}

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 70_000,
  expect: {timeout: 10_000},
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', {open:'never'}]],
  use: {
    baseURL,
    headless: true,
    actionTimeout: 12_000,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    launchOptions: process.env.WELLNEXA_QA_CHROMIUM
      ? {executablePath: process.env.WELLNEXA_QA_CHROMIUM} : undefined,
  },
  webServer: override ? undefined : {
    command: 'npm run dev:demo',
    url: baseURL,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
