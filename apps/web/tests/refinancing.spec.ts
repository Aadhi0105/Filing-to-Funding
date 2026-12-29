import { readFile } from "node:fs/promises";
import { polished } from "./layout";
import { expect, test } from "@playwright/test";

test.skip(process.env.FILING_TEST_DEBT_UI !== "1", "Run against the local v0005 catalog.");

test("models the chosen maturity share and exports the official source", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?section=debt&company=0000049826&mode=filed_by&filed_by=2026-02-13");
  await page.getByText("View maturity amounts and citations", { exact: true }).click();
  await expect(page.getByRole("link", { name: "Model refinancing for FY2026" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Model refinancing for FY2031" })).toHaveCount(0);
  await page.getByRole("link", { name: "Model refinancing for FY2027" }).click();
  await expect(page).toHaveURL(/filed_by=2026-02-13/);
  await expect(page.getByLabel("Principal in USD")).toHaveValue(polished ? "1,467,000,000" : "1467000000");
  await expect(page.getByLabel("Principal in USD")).toHaveAttribute("readonly", "");
  await expect(page.getByRole("link", { name: "SEC maturity source" })).toHaveAttribute("href", /#f-1131$/);
  await (polished ? page.getByLabel("Share repricing (%)").fill("50")
    : page.getByLabel("Share repricing (0 to 1)").fill("0.5"));
  await page.getByRole("button", { name: "Calculate scenario" }).click();
  await expect(page.getByRole("table", { name: "Funding shock sensitivity" })).toContainText("$7,335,000");
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  const csv = await readFile(await (await pending).path(), "utf8");
  expect(csv).toContain('"debt_accession"');
  expect(csv).toContain('"0000049826-26-000008"');
  expect(csv).toContain('itw-20251231.htm#f-1131"');
  expect(csv).toContain('"filed_by","2026-02-13"');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("blocks a stale link and restores manual inputs on request", async ({ page }) => {
  const catalog = await (await page.request.get("/api/v1/datasets")).json();
  await page.goto(`/funding?mode=filed_by&filed_by=2026-02-12&debt_cik=0000049826&debt_accession=0000049826-26-000008&debt_year=2027&debt_version=${catalog.active_version}`);
  await expect(page.getByRole("alert").filter({ hasText: "This maturity bucket is unavailable" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Calculate scenario" })).toBeDisabled();
  await page.getByRole("button", { name: "Use manual principal" }).click();
  await expect(page.getByLabel("Principal in USD")).toBeEditable();
  await expect(page.getByLabel("Principal in USD")).toHaveValue(polished ? "100,000,000" : "100000000");
  await expect(page).not.toHaveURL(/debt_accession/);
  await page.getByRole("button", { name: "Calculate scenario" }).click();
  await expect(page.getByRole("table", { name: "Funding shock sensitivity" })).toContainText("$250,000");
});
