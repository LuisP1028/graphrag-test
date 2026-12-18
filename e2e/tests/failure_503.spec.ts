import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

test("surfaces HTTP 503 model_unavailable error recovery panel when HF model fails", async ({
  page,
}) => {
  const repoRoot = path.resolve(import.meta.dirname, "../..");
  const port = 8012;
  const dbPath = path.join(repoRoot, "data/graphrag.sqlite");
  expect(fs.existsSync(dbPath)).toBe(true);

  const proc = spawn(
    "python3",
    ["-m", "graphrag_kl", "serve", "--host", "127.0.0.1", "--port", String(port), "--frontend"],
    {
      cwd: repoRoot,
      env: {
        ...process.env,
        GRAPHRAG_LLM_MODEL: "nonexistent/missing-offline-0.5b",
        GRAPHRAG_DEVICE: "cpu",
        GRAPHRAG_SERVE_FRONTEND: "1",
        HF_HUB_OFFLINE: "1",
        TRANSFORMERS_OFFLINE: "1",
      },
      stdio: "ignore",
    }
  );

  try {
    // Wait until server responds on /api/health and LLM state reaches failed
    const deadline = Date.now() + 45_000;
    let ready = false;
    while (Date.now() < deadline) {
      try {
        const res = await fetch(`http://127.0.0.1:${port}/api/health`);
        if (res.ok) {
          const data = (await res.json()) as {
            models: { llm: { state: string } };
          };
          if (data.models.llm.state === "failed") {
            ready = true;
            break;
          }
        }
      } catch {
        // retry
      }
      await new Promise((r) => setTimeout(r, 500));
    }
    expect(ready).toBe(true);

    await page.goto(`http://127.0.0.1:${port}/`);
    await expect(page.getByTestId("model-status")).toContainText("failed");

    await page.getByTestId("starter-query-0").click();
    await expect(page.getByTestId("error-panel")).toBeVisible();
    await expect(page.getByTestId("error-panel")).toContainText("503");
    await expect(page.getByTestId("error-panel")).toContainText("model_unavailable");
  } finally {
    proc.kill("SIGTERM");
  }
});
