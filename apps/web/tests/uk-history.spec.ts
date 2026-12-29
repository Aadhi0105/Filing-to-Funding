import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const candidate = JSON.parse(readFileSync(join(__dirname, "../../../pipelines/uk_corrected_candidate.json"), "utf8"));
const reviewed = candidate.reviewed_through as string;

type Report = {
  lei: string; period_end: string; facts: Record<string, { amount: string }>;
  basis_changes: { metric: string; reason: string }[];
};
const reportsFor = (ticker: string) => (candidate.reports as Report[])
  .filter((report) => candidate.issuers[report.lei].ticker === ticker)
  .sort((left, right) => left.period_end.localeCompare(right.period_end));
const tickers = Object.values(candidate.issuers as Record<string, { ticker: string }>).map((issuer) => issuer.ticker);

const open = (page: Page, ticker: string, cutoff = reviewed, version = "uk-v0003", year = "2025") => page.goto(
  `/international/uk?dataset_version=${version}&period_end=${year}-12-31&filed_by=${cutoff}&company=${ticker}`);
const reasons = (page: Page) => page.getByRole("note", { name: "Why the line breaks" });

test.beforeEach(() => test.skip(process.env.FILING_TEST_UK_CORRECTED !== "1", "Requires uk-v0003 to be active"));

for (const ticker of tickers) {
  test(`${ticker} charts six reviewed years and explains every break`, async ({ page }) => {
    await open(page, ticker);
    const history = page.getByRole("region", { name: / by year$/ });
    for (const metric of ["operating_cash_flow", "current_assets", "current_liabilities", "cash"]) {
      await page.getByLabel("Chart metric").selectOption(metric);
      await expect(page.getByTestId("metric-chart").locator("canvas")).toBeVisible();
      const reports = reportsFor(ticker);
      const values = await history.locator("tbody td[data-value]").evaluateAll(
        (cells) => cells.map((cell) => cell.getAttribute("data-value")));
      expect(values).toEqual(reports.map((report) => report.facts[metric].amount));
      const expected = reports.flatMap((report) => report.basis_changes.filter((change) => change.metric === metric)
        .map((change) => `FY${report.period_end.slice(0, 4)}: ${change.reason}`));
      if (expected.length) await expect(reasons(page).getByRole("listitem")).toHaveText(expected);
      else await expect(reasons(page)).toHaveCount(0);
    }
  });
}

test("hover text is plain wording in every version", async ({ page }) => {
  for (const [version, extra] of [["uk-v0003", "New line: Interest paid moved"], ["uk-v0002", "Consolidated, as first filed"]]) {
    await open(page, "TPK", reviewed, version);
    const chart = page.getByTestId("metric-chart");
    const box = (await chart.boundingBox())!;
    await chart.hover({ position: { x: box.width - 60, y: box.height / 2 }, force: true });
    const tooltip = page.locator(".chart-tooltip");
    await expect(tooltip).toContainText("FY2025");
    await expect(tooltip).toContainText(extra);
    await expect(tooltip).not.toContainText("|");
  }
});

test("Costain's restated 2023 figures wait for the 2024 report", async ({ page }) => {
  const row = page.locator("#issuer-COST");
  await open(page, "COST", "2025-05-27", "uk-v0003", "2023");
  await expect(row).toContainText("324.5");
  await expect(page.getByText("398.1")).toHaveCount(0);
  await expect(reasons(page)).toHaveCount(0);
  await open(page, "COST", "2025-05-28", "uk-v0003", "2023");
  await expect(row).toContainText("324.5");
  for (const amount of ["398.1", "306.6", "69.8"]) {
    await expect(page.getByRole("link", { name: amount, exact: true })).toBeVisible();
  }
  await expect(reasons(page)).toContainText("customer cash held in trust");
});

test("the chart and its reasons fit a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "COST");
  await expect(reasons(page)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
