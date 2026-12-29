import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const enabled = process.env.FILING_TEST_SHARED_EXPLORER === "1";
const uk = JSON.parse(readFileSync(join(__dirname, "../../../pipelines/uk_corrected_candidate.json"), "utf8"));
type Report = { lei: string; period_end: string; facts: Record<string, { amount: string }>; basis_changes: { metric: string; reason: string }[] };
const cards = { us: 10, jp: 4, uk: 10 };
const address = { us: "/overview", jp: "/overview?market=jp", uk: "/overview?market=uk" };

const main = (page: Page) => page.getByRole("main");
const alert = (page: Page) => main(page).getByRole("alert");
const rows = (page: Page) => page.getByTestId("chart-data-row");
const metricRow = (page: Page, name: string) => page.getByTestId("metric-row").filter({ has: page.getByRole("button", { name, exact: true }) });
const values = (page: Page) => rows(page).locator("[data-value]").evaluateAll((cells) => cells.map((cell) => cell.getAttribute("data-value")));
const openData = (page: Page) => page.getByText("View chart data", { exact: true }).click();
const switchTo = (page: Page, name: string) => page.getByRole("navigation", { name: "Filing market" }).getByRole("link", { name, exact: true }).click();

test("Japan and UK companies stay out of Explorer unless the setting is on", async ({ page }) => {
  test.skip(enabled, "Requires a build without the shared Explorer");
  await page.goto("/?market=uk");
  await expect(page.getByRole("heading", { name: "Company Explorer" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Filing market" })).toHaveCount(0);
  await expect(page.getByLabel("Company", { exact: true })).toHaveValue("0000049826");
});

test.describe("shared Explorer", () => {
  test.beforeEach(() => test.skip(!enabled, "Requires the shared Explorer"));

  for (const market of ["us", "jp", "uk"] as const) {
    test(`every ${market} card opens only that company with its chart`, async ({ page }) => {
      test.setTimeout(120_000);
      await page.goto(address[market]);
      const articles = page.locator(".cohort-card");
      await expect(articles).toHaveCount(cards[market]);
      const names = await articles.locator("h2").allTextContents();
      const links = await articles.getByRole("link").evaluateAll((all) => all.map((link) => link.getAttribute("href")!));
      expect(new Set(links).size).toBe(cards[market]);
      for (const [index, link] of links.entries()) {
        if (index === 0) await articles.first().getByRole("link").click();
        else await page.goto(link);
        await expect(page.locator(".issuer h2")).toHaveText(names[index]);
        await expect(page.getByTestId("metric-chart").locator("canvas")).toBeVisible();
        await expect(page.getByTestId("metric-row").first()).toBeVisible();
        await expect(page.locator("#filing-evidence a").first()).toHaveAttribute("href", /^https:\/\//);
        // The company picker is the only place that may name another company.
        const text = await main(page).evaluate((node) => {
          const copy = node.cloneNode(true) as HTMLElement;
          copy.querySelectorAll("select").forEach((select) => select.remove());
          return copy.textContent!;
        });
        for (const other of names) if (other !== names[index]) expect(text).not.toContain(other);
        // The page data must not carry another company's figures either.
        if (market !== "us") {
          const html = await (await page.request.get(link)).text();
          expect(html.match(/\/filing-history\/|#page=/g)!.length).toBeGreaterThan(0);
          if (market === "uk") {
            const numbers = new Set([...html.matchAll(/company\/(\w{8})\/filing-history/g)].map((match) => match[1]));
            expect(numbers.size).toBe(1);
          }
        }
      }
    });
  }

  test("UK chart, tables and break reasons match the reviewed dataset for every company", async ({ page }) => {
    test.setTimeout(120_000);
    for (const [lei, { ticker }] of Object.entries(uk.issuers as Record<string, { ticker: string }>)) {
      const reports = (uk.reports as Report[]).filter((report) => report.lei === lei)
        .sort((left, right) => left.period_end.localeCompare(right.period_end));
      await page.goto(`/?market=uk&company=${ticker}&dataset_version=uk-v0003`);
      await openData(page);
      for (const [metric, name] of [["operating_cash_flow", "Operating cash flow"], ["cash", "Cash and cash equivalents"],
        ["current_assets", "Current assets"], ["current_liabilities", "Current liabilities"]]) {
        await page.getByLabel("Chart metric").selectOption(metric);
        expect(await values(page)).toEqual(reports.map((report) => report.facts[metric].amount));
        await expect(metricRow(page, name).locator("[data-value]")).toHaveAttribute("data-value", reports.at(-1)!.facts[metric].amount);
        await expect(page.getByRole("note", { name: "Why the line breaks" }).getByRole("listitem")).toHaveText(
          reports.flatMap((report) => report.basis_changes.filter((change) => change.metric === metric)
            .map((change) => `FY${report.period_end.slice(0, 4)}: ${change.reason}`)));
      }
    }
  });

  test("Japan figures match the API for both years", async ({ page }) => {
    for (const end of ["2026-03-31", "2025-03-31"]) {
      const report = await (await page.request.get("/api/v1/japan/liquidity?period_end=" + end)).json();
      for (const issuer of report.issuers) {
        await page.goto(`/?market=jp&company=${issuer.ticker}&period_end=${end}`);
        await expect(metricRow(page, "Operating cash flow").locator("[data-value]"))
          .toHaveAttribute("data-value", String(issuer.facts.operating_cash_flow.amount_jpy_millions));
        await expect(metricRow(page, "Working capital").locator("[data-value]")).toHaveAttribute("data-value", String(issuer.working_capital));
        await expect(metricRow(page, "Current ratio")).toContainText(Number(issuer.current_ratio) + "×");
        await expect(page.locator("#filing-evidence .explorer-filing")).toHaveCount(issuer.filings.length);
      }
    }
  });

  test("the address pins the company, dataset, year, cutoff and metric", async ({ page }) => {
    await page.goto("/?market=uk&company=TPK");
    await expect(page).toHaveURL(/company=TPK/);
    await expect(page).toHaveURL(/dataset_version=uk-v0003.*period_end=2025-12-31.*filed_by=2026-12-28/);
    await page.getByLabel("Chart metric").selectOption("current_ratio");
    await expect(page).toHaveURL(/metric=current_ratio/);
    await page.getByLabel("Company", { exact: true }).selectOption("COST");
    await expect(page.locator(".issuer h2")).toHaveText(/Costain/);
    await page.getByLabel("Fiscal year end").selectOption("2023-12-31");
    await expect(page.locator("#filing-evidence")).toContainText("FY2023");
    await page.getByLabel("Received by registry (London)").fill("2025-05-27");
    await page.getByRole("button", { name: "Apply date" }).click();
    await expect(page).toHaveURL(/filed_by=2025-05-27/);
    await expect(page.getByRole("heading", { name: "Current ratio history" })).toBeVisible();
    await expect(page.getByText("398.1")).toHaveCount(0);
    await page.goto(page.url().replace("2025-05-27", "2025-05-28"));
    await expect(page.getByRole("heading", { name: "Current ratio history" })).toBeVisible();
    await expect(page.locator(".revisions")).toContainText("£324.5M");
    await expect(page.locator(".revisions")).toContainText("£398.1M");
  });

  test("a chosen year shows its own evidence, and a missing year says why", async ({ page }) => {
    await page.goto("/?market=uk&company=TPK&dataset_version=uk-v0003&filed_by=2026-06-08");
    await expect(metricRow(page, "Operating cash flow")).toContainText("Not received by this cutoff");
    await expect(page.locator("#filing-evidence")).toContainText("No annual report had reached the registry");
    await openData(page);
    await page.getByRole("button", { name: "Show filing evidence for FY2021" }).click();
    await expect(page.locator("#filing-evidence")).toContainText("£329.3M");
    await expect(page.locator("#filing-evidence").getByRole("link", { name: "Filing page 123" })).toBeVisible();
  });

  test("switching markets restores each market's own selection", async ({ page }) => {
    const archived = "/?company=0001024478&mode=platform_snapshot&dataset_version=v0002&duration=annual&period=2026-0";
    await page.goto(archived);
    await expect(page.locator(".issuer h2")).toHaveText(/Rockwell/);
    await switchTo(page, "United Kingdom");
    await page.getByLabel("Company", { exact: true }).selectOption("KLR");
    await expect(page.locator(".issuer h2")).toHaveText(/Keller/);
    await switchTo(page, "Japan");
    await expect(page.locator(".issuer .ticker")).toHaveText(/^TSE/);
    await switchTo(page, "United States");
    await expect(page.locator(".issuer h2")).toHaveText(/Rockwell/);
    await expect(page.getByLabel("Snapshot version")).toHaveValue("v0002");
    await expect(page).not.toHaveURL(/market=/);
    await switchTo(page, "United Kingdom");
    await expect(page.locator(".issuer h2")).toHaveText(/Keller/);
    await expect(page.getByRole("link", { name: "Overview", exact: true })).toHaveAttribute("href", /market=uk/);
    await expect(page.getByRole("link", { name: "Peer Comparison" })).toHaveAttribute("href", "/peers");
  });

  test("each problem has its own message and shows no figures", async ({ page }) => {
    const uks = "/?market=uk&company=TPK&";
    for (const [link, message] of [
      ["/?market=fr&company=TPK", "This filing market is not available"],
      ["/?market=uk&company=HON", "This company is not in the selected UK dataset"],
      ["/?market=jp&company=TPK", "This company is not in the selected Japan dataset"],
      ["/?company=TPK", "This company is not in the selected U.S. dataset"],
      [uks + "filed_by=2026-02-30", "Choose one valid cutoff"],
      [uks + "dataset_version=uk-v9999", "Choose an available UK dataset"],
      [uks + "period_end=2019-12-31", "Choose a reporting year"],
    ]) {
      await page.goto(link);
      await expect(alert(page)).toContainText(message);
      await expect(page.locator(".issuer")).toHaveCount(0);
      await expect(page.getByTestId("metric-row")).toHaveCount(0);
      await expect(page.getByTestId("metric-chart")).toHaveCount(0);
    }
    await page.goto("/?market=uk&company=HON");
    await page.getByLabel("Company", { exact: true }).selectOption("COST");
    await expect(page.locator(".issuer h2")).toHaveText(/Costain/);
  });

  test("the page works by keyboard and fits a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    for (const market of ["uk", "jp"] as const) {
      await page.goto(address[market]);
      const link = page.locator(".cohort-card").nth(1).getByRole("link");
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page.getByTestId("metric-chart").locator("canvas")).toBeVisible();
      const row = page.getByTestId("metric-row").first().getByRole("button");
      await row.focus();
      await page.keyboard.press("Enter");
      await expect(row).toHaveAttribute("aria-pressed", "true");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    }
  });
});
