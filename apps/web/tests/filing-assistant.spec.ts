import { expect, test } from "@playwright/test";

test("answers with filing anchors and updates evidence at the selected cutoff", async ({ page }) => {
  await page.goto("/filing-assistant?mode=filed_by&filed_by=2026-02-12");
  const ask = page.getByRole("button", { name: "Ask the filing assistant" });
  const answer = page.getByRole("status", { name: "Filing answer" });
  await ask.click();
  await expect(answer).toContainText("$1,775,000,000");
  await expect(answer.getByRole("link", { name: "2025", exact: true })).toHaveAttribute("href", /itw-20241231\.htm#f-1137$/);

  await page.getByLabel("Filed by (New York time)").fill("2026-02-13");
  await ask.click();
  await expect(answer).toContainText("$2,466,000,000");
  await expect(answer.getByRole("link", { name: "2026", exact: true })).toHaveAttribute("href", /itw-20251231\.htm#f-1130$/);

  await page.getByLabel("Company", { exact: true }).selectOption("DOV");
  await page.getByRole("button", { name: "Net availability", exact: true }).click();
  await ask.click();
  await expect(answer).toContainText("does not quantify net availability");
  await expect(answer.getByRole("link", { name: "Reported draws at year-end" })).toBeVisible();
});

test("withholds later-reviewed notes during archive replay", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/filing-assistant?mode=platform_snapshot&dataset_version=v0003");
  await page.getByRole("button", { name: "Ask the filing assistant" }).click();
  await expect(page.getByRole("status", { name: "Filing answer" })).toContainText(
    "reviewed debt notes were added separately",
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
