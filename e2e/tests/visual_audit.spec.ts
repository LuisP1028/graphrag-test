import { expect, test } from "@playwright/test";

test.describe("Visual & Spatial Layout Audit", () => {
  test("verifies legend swatches, edge layer toggle, zero node collisions, and responsive desktop/mobile fit", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByTestId("cytoscape-canvas")).toBeVisible();

    // 9 node legend swatches + edge legend rendered
    await expect(page.getByTestId("legend-swatch")).toHaveCount(9);
    await expect(page.getByTestId("edge-legend")).toBeVisible();

    // Canvas node positions have zero overlapping centers
    const stats = await page.evaluate(() => {
      const dbg = window.__GRAPHRAG_DEBUG__;
      if (!dbg) return null;
      const pos = dbg.getNodePositions();
      const ids = Object.keys(pos);
      let overlaps = 0;
      for (let i = 0; i < ids.length; i++) {
        for (let j = i + 1; j < ids.length; j++) {
          const dx = Math.abs(pos[ids[i]].x - pos[ids[j]].x);
          const dy = Math.abs(pos[ids[i]].y - pos[ids[j]].y);
          if (dx < 20 && dy < 20) overlaps++;
        }
      }
      return { nodes: dbg.getCanvasNodeCount(), edges: dbg.getCanvasEdgeCount(), overlaps };
    });

    expect(stats).not.toBeNull();
    expect(stats!.nodes).toBeGreaterThan(40);
    expect(stats!.edges).toBeGreaterThan(100);
    expect(stats!.overlaps).toBe(0);

    // Edge layer toggle narrows and restores edge visibility cleanly
    await page.getByRole("button", { name: "Supply Chain" }).click();
    const supplyEdgeCount = await page.evaluate(
      () => window.__GRAPHRAG_DEBUG__?.getCanvasEdgeCount() ?? 0
    );
    expect(supplyEdgeCount).toBeGreaterThan(0);
    expect(supplyEdgeCount).toBeLessThan(stats!.edges);

    await page.getByRole("button", { name: "All Edges" }).click();
    const restoredEdgeCount = await page.evaluate(
      () => window.__GRAPHRAG_DEBUG__?.getCanvasEdgeCount() ?? 0
    );
    expect(restoredEdgeCount).toBe(stats!.edges);

    // Methodology drawer expands and collapses cleanly without horizontal overflow
    await page.getByRole("button", { name: /Methodology/i }).click();
    await expect(page.getByTestId("equation-panel")).toContainText("4-Tier Missing-Data Policy");
    await page.getByRole("button", { name: /Hide Methodology/i }).click();

    // Desktop horizontal overflow check
    const desktopOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1
    );
    expect(desktopOverflow).toBe(false);

    // Laptop 1280x800 horizontal overflow check
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.waitForTimeout(250);
    const laptopOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1
    );
    expect(laptopOverflow).toBe(false);

    // Mobile 390x844 horizontal overflow + canvas fit check
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(250);
    const mobileStats = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      canvasWidth: document.querySelector("[data-testid='cytoscape-canvas']")?.clientWidth ?? 0,
    }));
    expect(mobileStats.overflow).toBe(false);
    expect(mobileStats.canvasWidth).toBeGreaterThan(280);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });
});
