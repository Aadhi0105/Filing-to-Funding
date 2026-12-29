import { expect, test } from "@playwright/test";
import { shown } from "./layout";

test("replays the ten-company release with filing evidence and cash coverage gaps", async ({ page }) => {
  const catalog = await (await page.request.get("/api/v1/datasets")).json();
  test.skip(!catalog.versions.some((entry: { version: string }) => entry.version === "v0006"),
    "Publish the reviewed local peer candidate to exercise replay.");
  const selected = "mode=platform_snapshot&dataset_version=v0006";
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/peers?${selected}&period_end=2026-09-30`);
  const table = page.getByRole("region", { name: "Peer comparison table" });
  await expect(table.locator("tbody tr")).toHaveCount(10);
  await expect(table.getByRole("row", { name: /XYL/ })).toContainText("$242M");
  await expect(page.getByRole("button", { name: "Export CSV" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  await page.goto(`/?company=0000030625&duration=quarter&period=2026-3&${selected}`);
  await expect(page.getByRole("heading", { name: /Flowserve/ })).toBeVisible();
  const metric = (name: string) => page.getByTestId("metric-row").filter({
    has: page.getByRole("button", { name, exact: true }),
  });
  await expect(metric("Free cash flow")).toContainText(shown("$126,866,000"));
  await expect(metric("Cash ratio")).toContainText("Missing compatible inputs");
  await expect(page.locator("#filing-evidence").getByRole("link").first())
    .toHaveAttribute("href", /https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/30625\//);

  await page.goto("/peers?mode=platform_snapshot&dataset_version=v0005&period_end=2026-09-30");
  await expect(table.locator("tbody tr")).toHaveCount(6);
  await expect(table.getByRole("row", { name: /XYL/ })).toHaveCount(0);
});
