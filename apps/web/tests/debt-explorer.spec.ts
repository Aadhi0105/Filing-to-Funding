import { expect, test } from "@playwright/test";
import { chooseFilter } from "./layout";

test.skip(process.env.FILING_TEST_DEBT_UI !== "1", "Run against the local v0005 catalog.");

test("opens Company Explorer debt analytics with charts, exact amounts, and filing evidence", async ({ page }) => {
  await page.goto("/?company=0000049826&duration=quarter&period=2026-2");
  await expect(page.getByRole("heading", { name: "Free cash flow history" })).toBeVisible();
  await page.getByRole("button", { name: "Debt & revolvers" }).click();
  await expect(page.getByLabel("Fiscal period", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("debt-maturity-chart").locator("canvas")).toBeVisible();
  await expect(page.getByRole("link", { name: "SEC 10-K 0000049826-26-000008" })).toBeVisible();
  await expect(page).toHaveURL(/section=debt/);
  await page.getByText("View maturity amounts and citations", { exact: true }).click();
  const table = page.getByRole("table", { name: "Debt maturity amounts" });
  await expect(table.getByRole("link", { name: "FY2026 filing source, $999,000,000" })).toHaveAttribute("href", /#f-1130$/);
  await expect(table.getByRole("row", { name: /FY2031 and thereafter/ })).toContainText("$3,872,000,000");
  await expect(table.getByRole("row", { name: /FY2029/ })).toContainText("$0");
  await expect(page.getByRole("region", { name: "Revolving credit", exact: true })).toContainText("Reported net availability");
  await page.getByRole("button", { name: "Cash flow & metrics" }).click();
  await expect(page.getByLabel("Fiscal period", { exact: true })).toHaveValue("2026-2");
  await expect(page).not.toHaveURL(/section=debt/);
});

test("tracks historical filing eligibility and archive contents", async ({ page }) => {
  await page.goto("/?company=0000049826&section=debt&mode=filed_by&filed_by=2025-02-13");
  await expect(page.getByLabel("Company", { exact: true })).toHaveValue("0000049826");
  await expect(page.getByRole("status").filter({ hasText: "No reviewed annual debt note" })).toBeVisible();
  await page.getByLabel("Filed by date", { exact: true }).fill("2026-02-12");
  await expect(page.getByRole("link", { name: "SEC 10-K 0000049826-25-000007" })).toBeVisible();
  await page.getByLabel("Filed by date", { exact: true }).fill("2026-02-13");
  await expect(page.getByRole("link", { name: "SEC 10-K 0000049826-26-000008" })).toBeVisible();
  await expect(page.getByRole("link", { name: "SEC 10-K 0000049826-25-000007" })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Debt & revolvers" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Filed by date", { exact: true })).toHaveValue("2026-02-13");
  await expect(page.getByRole("link", { name: "SEC 10-K 0000049826-26-000008" })).toBeVisible();

  await chooseFilter(page, "Platform snapshot");
  await page.getByLabel("Snapshot version").selectOption("v0004");
  await expect(page.getByRole("status").filter({ hasText: "Debt notes were not published in this snapshot." })).toBeVisible();
  await expect(page.getByTestId("debt-maturity-chart")).toHaveCount(0);
  await page.getByLabel("Snapshot version").selectOption("v0005");
  await expect(page.getByTestId("debt-maturity-chart").locator("canvas")).toBeVisible();
});

test("distinguishes partial principal, unquantified balances, and reported zero on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?company=0001024478&section=debt");
  await expect(page.getByRole("link", { name: "Broader schedule includes interest" })).toBeVisible();
  await page.getByText("View maturity amounts and citations", { exact: true }).click();
  const table = page.getByRole("table", { name: "Debt maturity amounts" });
  await expect(table.getByRole("row", { name: /FY2027/ })).toContainText("Unquantified");
  await expect(table.getByRole("row", { name: /FY2028/ })).toContainText("$250,000,000");
  await expect(table.getByRole("row", { name: /FY2030/ })).toContainText("Unquantified");
  const credit = page.getByRole("region", { name: "Revolving credit", exact: true });
  await expect(credit.getByText("Unquantified", { exact: true })).toHaveCount(3);
  await expect(credit).toContainText("November 2030");
  await expect(credit).toContainText("Month precision");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  await page.getByLabel("Company", { exact: true }).selectOption("0000029905");
  await expect(credit.getByRole("link", { name: "Draws at year-end filing source, $0" })).toHaveAttribute("href", /#f-1220$/);
  await expect(credit).toContainText("Stated expiry reached by the selected cutoff");
});

test("shows facility adjustments and the unresolved maturity reconciliation", async ({ page }) => {
  await page.goto("/?company=0000832101&section=debt");
  const credit = page.getByRole("region", { name: "Revolving credit", exact: true });
  await expect(credit.getByRole("link", { name: "Reported net availability filing source, $568,600,000" })).toHaveAttribute("href", /#f-1000$/);
  await expect(credit).toContainText("$571,200,000");
  await expect(credit.getByRole("link", { name: "Letters of credit using facility capacity filing source, $2,600,000" })).toHaveAttribute("href", /#f-999$/);

  await page.getByLabel("Company", { exact: true }).selectOption("0000059527");
  await expect(page.getByRole("region", { name: "Debt maturities" })).toContainText("$4,000");
  await expect(credit).toContainText("$858,000,000");
  await page.getByLabel("Company", { exact: true }).selectOption("0000091142");
  await expect(page.getByRole("region", { name: "Debt maturities" })).toContainText("Amounts after FY2030 were unquantified");
});
