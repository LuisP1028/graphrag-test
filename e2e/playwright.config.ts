import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

const repoRoot = path.resolve(import.meta.dirname, "..");
const cachedChrome = path.join(
  os.homedir(),
  "Library/Caches/ms-playwright/chromium-1260/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
);

const launchOptions = fs.existsSync(cachedChrome) ? { executablePath: cachedChrome } : {};

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  fullyParallel: false,
  timeout: 120_000,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:8011",
    trace: "retain-on-failure",
    launchOptions,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command:
      "python3 -m graphrag_kl serve --host 127.0.0.1 --port 8011 --frontend",
    cwd: repoRoot,
    url: "http://127.0.0.1:8011/api/health",
    timeout: 90_000,
    reuseExistingServer: !process.env.CI,
  },
});
