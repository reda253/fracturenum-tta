// Smoke tests (plan_website.md §8). Uses the installed Chrome: no browser download.
// The terrain tiles are blocked so the tests also cover the offline relief.
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  timeout: 45_000,
  fullyParallel: false,
  reporter: "list",
  use: {
    // E2E_URL=http://localhost:8080 npm run e2e   tests the Docker image instead
    baseURL: process.env.E2E_URL ?? "http://localhost:4173",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
  },
  webServer: process.env.E2E_URL ? undefined : {
    command: "npm run build && npm run preview -- --port 4173 --strictPort",
    url: "http://localhost:4173",
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
