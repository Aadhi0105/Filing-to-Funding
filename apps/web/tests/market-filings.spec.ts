import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const enabled = process.env.FILING_TEST_SHARED_FILINGS === "1";
const read = (path: string) => JSON.parse(readFileSync(join(__dirname, "../../..", path), "utf8"));
const uk = read("pipelines/uk_corrected_candidate.json");
const rows = (page: Page) => page.getByTestId("filing-row");
const alert = (page: Page) => page.getByRole("main").getByRole("alert");
const menu = (page: Page) => page.getByLabel("Workspace navigation");
const summary = (page: Page) => rows(page).evaluateAll((all) => all.map((row) => [
  row.querySelector("small")!.textContent, (row as HTMLElement).dataset.period, (row as HTMLElement).dataset.available,
  [...row.querySelectorAll("a")].find((link) => link.textContent!.startsWith("View report"))!.href].join(" ")).sort());

test("the old pages and menu stay unless the setting is on", async ({ page }) => {
  test.skip(enabled, "Requires a build without the shared filing history");
  await page.goto("/international/japan");
  await expect(page.getByRole("heading", { name: "Japan liquidity pilot" })).toBeVisible();
  await expect(menu(page).getByRole("link", { name: "Japan Pilot" })).toBeVisible();
  await page.goto("/peers");
  await expect(page.getByText("This page covers U.S. companies only")).toHaveCount(0);
});

test.describe("shared filing history", () => {
  test.beforeEach(() => test.skip(!enabled, "Requires the shared filing history"));

  test("every UK report appears once with its receipt day, link and later figures", async ({ page }) => {
    await page.goto("/data-quality?market=uk&dataset_version=uk-v0003");
    const expected = uk.reports.map((report: { lei: string; period_end: string; statutory: { received_on: string; url: string } }) =>
      ["LSE " + uk.issuers[report.lei].ticker, report.period_end, report.statutory.received_on, report.statutory.url].join(" ")).sort();
    expect(expected).toHaveLength(60);
    expect(await summary(page)).toEqual(expected);
    const comparatives = uk.reports.flatMap((report: { comparatives: unknown[] }) => report.comparatives);
    await expect(rows(page).getByRole("link", { name: /, received / })).toHaveCount(comparatives.length);
    const costain = rows(page).filter({ hasText: "LSE COST" }).and(page.locator('[data-period="2023-12-31"]'));
    await expect(costain).toContainText("Operating cash flow £69.8M, received May 28, 2025");
    await expect(page.getByText("Companies House received each report")).toBeVisible();
    await expect(page.getByText("Reviewed through Dec 28, 2026.")).toBeVisible();
  });

  test("every Japan report appears once", async ({ page }) => {
    const expected: string[] = [];
    for (const end of ["2026-03-31", "2025-03-31"]) {
      const report = await (await page.request.get("/api/v1/japan/liquidity?dataset_version=jp-v0003&period_end=" + end)).json();
      for (const issuer of report.issuers) for (const filing of issuer.filings) {
        expected.push(["TSE " + issuer.ticker, end, filing.filed_on, filing.evidence_url].join(" "));
      }
    }
    await page.goto("/data-quality?market=jp&dataset_version=jp-v0003");
    expect(expected.length).toBeGreaterThanOrEqual(8);
    expect(await summary(page)).toEqual(expected.sort());
    await expect(rows(page).filter({ hasText: "Amendment" }).getByText("Executive remuneration. Liquidity figures unchanged.")).toBeVisible();
    await expect(page.getByText("EDINET public record days")).toBeVisible();
    await expect(page.getByText("Reviewed through Jun 24, 2026 for years ended Mar 31, 2026, and Jul 31, 2025 for years ended Mar 31, 2025.")).toBeVisible();
  });

  test("Japan's yields and comparison rules moved to Company Explorer", async ({ page }) => {
    const yields = page.getByRole("region", { name: "Japanese government bond yields" });
    for (const end of ["2026-03-31", "2025-03-31"]) {
      const { benchmark } = await (await page.request.get("/api/v1/japan/liquidity?dataset_version=jp-v0003&period_end=" + end)).json();
      await page.goto("/?market=jp&company=6501&dataset_version=jp-v0003&period_end=" + end);
      expect(await yields.locator("dd").allTextContents()).toEqual(["2Y", "5Y", "10Y"].map((term) => benchmark.yields_percent[term] + "%"));
      await expect(yields.getByRole("link", { name: "Japan Ministry of Finance" })).toHaveAttribute("href", benchmark.source_url);
      await expect(page.getByText("JGB yields are yen sovereign benchmarks")).toBeVisible();
    }
    await page.goto("/?market=jp&company=6501&dataset_version=jp-v0003&period_end=2026-03-31&filed_by=2026-03-31");
    await expect(yields).toContainText("The year-end yields were unavailable at this cutoff.");
    await page.goto("/?market=uk&company=TPK");
    await expect(page.getByText("They are not a sample of the market.")).toBeVisible();
    await expect(yields).toHaveCount(0);
  });

  test("the company filter, archived datasets and links to Explorer work", async ({ page }) => {
    await page.goto("/data-quality?market=uk");
    await page.getByLabel("Company", { exact: true }).selectOption("COST");
    await page.getByRole("button", { name: "Show filings" }).click();
    await expect(rows(page)).toHaveCount(6);
    await expect(page).toHaveURL(/company=COST/);
    await page.getByRole("link", { name: "Explore COST, year ended Dec 31, 2023" }).click();
    await expect(page.locator(".issuer h2")).toHaveText(/Costain/);
    await expect(page.locator("#filing-evidence")).toContainText("FY2023");
    await menu(page).getByRole("link", { name: "Data Quality & Filing History" }).click();
    await expect(rows(page)).toHaveCount(6);
    await page.goto("/data-quality?market=uk&dataset_version=uk-v0001");
    await expect(rows(page)).toHaveCount(20);
    await page.goto("/data-quality?market=jp&dataset_version=jp-v0001");
    await expect(rows(page)).toHaveCount(2);
  });

  test("old Japan and UK addresses reach the same pinned figures", async ({ page, request }) => {
    const pinned = "dataset_version=uk-v0003&period_end=2023-12-31&filed_by=2025-05-27";
    expect((await request.get("/international/uk?" + pinned, { maxRedirects: 0 })).status()).toBe(307);
    for (const old of [`${pinned}&company=COST#uk-company-history`, `${pinned}#issuer-COST`]) {
      await page.goto("/international/uk?" + old);
      await expect(page.locator(".issuer h2")).toHaveText(/Costain/);
      await expect(page).toHaveURL(/dataset_version=uk-v0003&period_end=2023-12-31&filed_by=2025-05-27/);
      await expect(page.getByTestId("metric-row").filter({ hasText: "Operating cash flow" })).toContainText("£55.7M");
      await expect(page.locator(".revisions")).not.toContainText("£69.8M");
    }
    const japan = "dataset_version=jp-v0002&period_end=2025-03-31&filed_by=2025-07-01";
    await page.goto(`/international/japan?${japan}#issuer-7011`);
    await expect(page.locator(".issuer .ticker")).toHaveText("TSE 7011");
    await expect(page).toHaveURL(new RegExp(japan));
    await page.goto(`/international/japan?${japan}`);
    await expect(page).toHaveURL(new RegExp("/overview\\?" + japan + "&market=jp"));
    await expect(page.locator(".cohort-card")).toHaveCount(2);
    await page.goto("/international/uk");
    await expect(page.locator(".cohort-card")).toHaveCount(10);
    await page.goto("/international/uk?dataset_version=uk-v9999&company=TPK");
    await expect(alert(page)).toContainText("Choose an available UK dataset");
  });

  test("Japan Pilot leaves the menu and U.S.-only pages say so", async ({ page }) => {
    for (const path of ["/peers", "/funding", "/research-tools", "/research-briefs"]) {
      await page.goto(path);
      await expect(page.getByText("This page covers U.S. companies only")).toBeVisible();
      await expect(menu(page).getByRole("link", { name: "Japan Pilot" })).toHaveCount(0);
    }
    await page.goto("/overview");
    await expect(page.getByText("This page covers U.S. companies only")).toHaveCount(0);
  });

  test("the U.S. history is unchanged and each market keeps its own selection", async ({ page }) => {
    await page.goto("/data-quality?cik=0001024478");
    await expect(page.getByRole("heading", { name: "ROK filing history" })).toBeVisible();
    const choose = (name: string) => page.getByRole("navigation", { name: "Filing market" }).getByRole("link", { name, exact: true }).click();
    await choose("United Kingdom");
    await page.getByLabel("Company", { exact: true }).selectOption("KLR");
    await page.getByRole("button", { name: "Show filings" }).click();
    await expect(rows(page)).toHaveCount(6);
    await choose("United States");
    await expect(page.getByRole("heading", { name: "ROK filing history" })).toBeVisible();
    await choose("United Kingdom");
    await expect(rows(page)).toHaveCount(6);
  });

  test("problems have their own message, and the page fits a phone", async ({ page }) => {
    for (const [link, message] of [["market=fr", "This filing market is not available"], ["market=uk&company=HON", "not in the selected UK dataset"],
      ["market=jp&dataset_version=jp-v9999", "Choose an available Japan dataset"]]) {
      await page.goto("/data-quality?" + link);
      await expect(alert(page)).toContainText(message);
      await expect(rows(page)).toHaveCount(0);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    for (const market of ["uk", "jp"]) {
      await page.goto("/data-quality?market=" + market);
      await expect(rows(page).first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
  });
});
