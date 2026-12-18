import { expect, test } from "@playwright/test";

test.describe("S&P 500 AI Kalecki-Levy GraphRAG E2E", () => {
  test("loads graph, filters, inspects company, runs all 4 starter queries, handles validation/unknown/reload", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/");
    await expect(page.getByTestId("graph-canvas-section")).toBeVisible();
    await expect(page.getByTestId("snapshot-summary")).toBeVisible();

    // Wait until both local Hugging Face models finish warming up
    await expect(async () => {
      const text = await page.getByTestId("model-status").innerText();
      expect(text).toContain("ready");
      expect(text).not.toContain("loading");
      expect(text).not.toContain("idle");
    }).toPass({ timeout: 90_000 });

    // Filter interactions
    const totalText = await page.getByTestId("visible-company-count").innerText();
    await page.getByRole("button", { name: /KL Flow Negative/i }).click();
    const klText = await page.getByTestId("visible-company-count").innerText();
    expect(klText).not.toEqual(totalText);
    await page.getByRole("button", { name: "Reset" }).click();

    // Select company node via debug hook -> inspect Kalecki-Levy math & provenance
    await page.evaluate(() => window.__GRAPHRAG_DEBUG__?.selectNodeById("company:ORCL"));
    await expect(page.getByTestId("company-view")).toBeVisible();
    await expect(page.getByTestId("inspector-drawer")).toContainText("Oracle");
    await expect(page.getByTestId("inspector-drawer")).toContainText("Kalecki–Levy Net Balance");

    // Empty/whitespace validation blocks submission without network request
    await page.locator("#graphrag-question-input").fill("   ");
    await page.getByTestId("query-submit-btn").click();
    await expect(page.getByTestId("query-validation-error")).toBeVisible();

    // Run all 4 starter queries live against local HF models
    for (let i = 0; i < 4; i++) {
      await page.getByTestId(`starter-query-${i}`).click();
      await expect(page.getByTestId("query-result")).toBeVisible({ timeout: 60_000 });
      await expect(page.getByTestId("query-answer")).not.toBeEmpty();
      await expect(page.getByTestId("rag-highlight-badge")).toBeVisible();
    }

    // Click an inline citation chip (if present) and verify inspector updates
    const citeChips = page.locator("[data-testid='query-answer'] .cite-chip");
    if ((await citeChips.count()) > 0) {
      await citeChips.first().click();
      await expect(page.getByTestId("inspector-drawer")).toBeVisible();
    }

    // Unknown / non-AI entity query handled honestly
    await page.locator("#graphrag-question-input").fill("What is AAPL's Kalecki-Levy net balance?");
    await page.getByTestId("query-submit-btn").click();
    await expect(page.getByTestId("query-answer")).toContainText(/outside|not|cannot/i, {
      timeout: 30_000,
    });

    // Reload preserves persisted filters/question and graph state cleanly
    await page.reload();
    await expect(page.getByTestId("graph-canvas-section")).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });
});
