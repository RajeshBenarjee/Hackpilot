import { defineConfig, devices } from "@playwright/test";

/**
 * One end-to-end run against a real API in fake mode. Both servers are started here on
 * their own ports (never reused), so a dev server on 8000/5173 is left alone.
 */
const API_PORT = Number(process.env.E2E_API_PORT ?? 8011);
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 5175);
export const API = `http://127.0.0.1:${API_PORT}`;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, trace: "retain-on-failure", ...devices["Desktop Chrome"] },
  webServer: [
    {
      command: `uv run python -m hackpilot --port ${API_PORT}`,
      cwd: "..",
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { MODE: "fake", AUTO_APPROVE: "false", CALL_CHANNEL: "phone", FAKE_CALL_DELAY_SECONDS: "2" },
    },
    {
      command: "npx vite --host 127.0.0.1 --bypass-lock",
      url: `http://127.0.0.1:${WEB_PORT}/login`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { WEB_PORT: String(WEB_PORT), HACKPILOT_API: API },
    },
  ],
});
