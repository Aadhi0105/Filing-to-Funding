import { expect, test, type Page } from "@playwright/test";
import { calculationSteps } from "../app/calculation-steps";
import { principalFromText, shareFromPercent, withSeparators } from "../app/funding-inputs";
import { chooseFilter, polished } from "./layout";

type Facts = Parameters<typeof calculationSteps>[0]["facts"];
const fact = (concept: string, value: number, start: string | null, end: string) => ({
  fact_id: value, accession: "0", concept, unit: "USD", value: String(value), reported_decimals: "-6", period_start: start, period_end: end,
  filed_on: "2026-10-28", accepted_at: null, filing_url: "https://www.sec.gov/", source_locator: "",
}) as Facts[number];
const quarter = [
  fact("operating_cash_flow", 1346e6, "2026-01-01", "2026-06-30"), fact("cash_capex_outflow", -187e6, "2026-01-01", "2026-06-30"),
  fact("operating_cash_flow", 2299e6, "2026-01-01", "2026-09-30"), fact("cash_capex_outflow", -289e6, "2026-01-01", "2026-09-30"),
];
const texts = (...args: Parameters<typeof calculationSteps>) => calculationSteps(...args).map(({ label, text }) => `${label}: ${text}`);

test("calculation steps reproduce the published value or are left out", () => {
  const base = { unit: "USD", facts: quarter, duration: "quarter" as const, periodEnd: "2026-09-30" };
  expect(texts({ ...base, metric: "free_cash_flow", value: "851000000" })).toEqual([
    "Operating cash flow: $2,299M (9 months to Sep 30, 2026) − $1,346M (6 months to Jun 30, 2026) = $953M",
    "Cash capital expenditure: $289M (9 months to Sep 30, 2026) − $187M (6 months to Jun 30, 2026) = $102M",
    "Free cash flow: $953M − $102M = $851M",
  ]);
  expect(texts({ ...base, metric: "operating_cash_flow", value: "953000000" })).toHaveLength(1);
  // A different published value, a missing filing, a repeated window and a withheld value all show no steps.
  expect(texts({ ...base, metric: "free_cash_flow", value: "851000001" })).toEqual([]);
  expect(texts({ ...base, metric: "free_cash_flow", value: "851000000", facts: quarter.slice(1) })).toEqual([]);
  expect(texts({ ...base, metric: "free_cash_flow", value: "851000000", facts: [...quarter, quarter[0]] })).toEqual([]);
  expect(texts({ ...base, metric: "free_cash_flow", value: null })).toEqual([]);
  const trailing = [fact("operating_cash_flow", 3126e6, "2025-01-01", "2025-12-31"), quarter[2],
    fact("operating_cash_flow", 2163e6, "2025-01-01", "2025-09-30")];
  expect(texts({ ...base, metric: "operating_cash_flow", value: "3262000000", facts: trailing, duration: "ttm" })).toEqual([
    "Operating cash flow: $3,126M (12 months to Dec 31, 2025) + $2,299M (9 months to Sep 30, 2026) − $2,163M (9 months to Sep 30, 2025) = $3,262M",
  ]);
  expect(texts({ ...base, metric: "current_ratio", unit: "x", value: "1.2937254901960784", facts: [
    fact("current_assets", 6598e6, null, "2026-09-30"), fact("current_liabilities", 5100e6, null, "2026-09-30")] })).toEqual([
    "Current ratio: $6,598M ÷ $5,100M = 1.29×"]);
});

test("percentages and separated amounts keep their exact value", () => {
  for (const [typed, sent] of [["25", "0.25"], ["0", "0"], ["100", "1"], ["7", "0.07"], ["12.5%", "0.125"], [".5", "0.005"], ["33.333", "0.33333"], ["010", "0.1"]]) {
    expect(shareFromPercent(typed), typed).toBe(sent);
  }
  for (const typed of ["", "-5", "101", "1e1", "abc", "1,5"]) expect(shareFromPercent(typed), typed).toBeNull();
  expect(principalFromText("$1,250,000.50")).toBe("1250000.50");
  expect(principalFromText("100000000")).toBe("100000000");
  for (const typed of ["1,5", "10,00", "", "-5", "1e9"]) expect(principalFromText(typed), typed).toBeNull();
  expect(withSeparators("1234567.5")).toBe("1,234,567.5");
  expect(withSeparators("abc")).toBe("abc");
});

test.describe("polished layout", () => {
  test.skip(!polished, "Set FILING_TEST_POLISHED_LAYOUT=1 for a site with the polished layout.");

  test("Japan and UK cards show the currency, unit and published precision", async ({ page }) => {
    const uk = await (await page.request.get("/api/v1/uk/liquidity?period_end=2025-12-31")).json();
    await page.goto("/overview?market=uk&period_end=2025-12-31");
    for (const issuer of uk.issuers) {
      const card = page.getByRole("article").filter({ hasText: "LSE " + issuer.ticker });
      for (const value of [issuer.facts.operating_cash_flow.amount_gbp_millions, issuer.working_capital]) {
        const [whole, fraction] = String(value).replace("-", "").split(".");
        await expect(card.locator("strong").filter({ hasText: `£${Number(whole).toLocaleString("en-GB")}${fraction ? "." + fraction : ""}M` }).first()).toBeVisible();
      }
      await expect(card.getByText(/^(Deducted|Not deducted)$/)).toHaveCount(1);
    }
    const japan = await (await page.request.get("/api/v1/japan/liquidity?period_end=2026-03-31")).json();
    await page.goto("/overview?market=jp&period_end=2026-03-31");
    for (const issuer of japan.issuers) {
      await expect(page.getByRole("article").filter({ hasText: "TSE " + issuer.ticker }))
        .toContainText(`¥${issuer.facts.operating_cash_flow.amount_jpy_millions.toLocaleString("en-US")}M`);
    }
  });

  test("Explorer explains a calculated figure and keeps exact values in the chart data", async ({ page }) => {
    await page.goto("/?company=0000049826&mode=platform_snapshot&dataset_version=v0007&duration=quarter&period=2026-3");
    const steps = page.getByRole("group", { name: "How this is calculated" });
    await expect(steps).toContainText("$2,299M (9 months to Sep 30, 2026) − $1,346M (6 months to Jun 30, 2026) = $953M");
    await expect(steps).toContainText("$953M − $102M = $851M");
    await expect(page.locator("#filing-evidence")).not.toContainText("cash capex outflow");
    const row = page.getByTestId("metric-row").filter({ has: page.getByRole("button", { name: "Free cash flow", exact: true }) });
    await expect(row.locator("td").first()).toHaveText("$851M");
    await expect(row.locator("td").first()).toHaveAttribute("data-value", "851000000");
    await page.getByText("View chart data").click();
    await expect(page.getByRole("region", { name: "Free cash flow chart data" })).toContainText("$851,000,000");
  });

  test("the company starts near the top on a desktop and a phone", async ({ page }) => {
    for (const [width, height, limit] of [[1280, 900, 450], [390, 844, 800]]) {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      const name = page.locator(".issuer h2");
      await expect(name).toBeVisible();
      expect((await name.boundingBox())!.y).toBeLessThan(limit);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
  });

  const refresh = async (page: Page, change: object) => page.route("**/api/v1/datasets", async (route) => {
    const response = await route.fetch();
    const catalog = await response.json();
    catalog.refresh = { ...catalog.refresh, publication_status: null, coverage_outcome: null, filing_coverage_stale: false,
      source_status: "review_required", source_check_overdue: false, treasury_available_through: "2026-12-28", treasury_coverage_stale: true, ...change };
    await route.fulfill({ response, json: catalog });
  });

  test("a routine review delay is one line, with the full notice in its details", async ({ page }) => {
    await refresh(page, {});
    await page.goto("/peers");
    const notice = page.locator(".refresh-notice");
    await expect(page.getByText("New data awaiting review")).toBeVisible();
    await expect(notice).toBeHidden();
    await page.locator(".status-line summary").focus();
    await page.keyboard.press("Enter");
    await expect(notice).toContainText("New Treasury rates are awaiting review.");
    await expect(notice).toBeVisible();
    await page.goto("/funding");
    await expect(notice).toBeVisible();
  });

  for (const [name, change] of Object.entries({
    "a failed check": { source_status: "failed" }, "an overdue check": { source_check_overdue: true },
    "a failed publication": { publication_status: "failed" }, "coverage on hold": { coverage_outcome: "held" },
    "a corrected filing": { coverage_outcome: "corrected" }, "an unknown status": { source_status: "unknown" },
    "old filing coverage": { filing_coverage_stale: true },
  })) {
    test(`${name} keeps the full warning`, async ({ page }) => {
      await refresh(page, change);
      for (const path of ["/peers", "/research-tools"]) {
        await page.goto(path);
        await expect(page.locator(".refresh-notice")).toBeVisible();
      }
    });
  }

  test("the peer chart matches the table for every metric", async ({ page }) => {
    await page.goto("/peers");
    await expect(page.locator("#peer-metric option").first()).toBeAttached();
    const metrics = await page.locator("#peer-metric option").evaluateAll((options) => options.map((option) => (option as HTMLOptionElement).value));
    expect(metrics.length).toBeGreaterThan(2);
    for (const metric of metrics) {
      await page.goto(`/peers?metric=${metric}`);
      const table = page.getByRole("region", { name: "Peer comparison table" });
      await expect(table).toBeVisible();
      const rows = await table.locator("tbody tr").evaluateAll((items) => items.map((row) => {
        const cells = row.querySelectorAll("th,td");
        return { ticker: cells[0].textContent!, value: cells[5].textContent!, withheld: Boolean(cells[5].querySelector(".filing-detail")) };
      }));
      const bars = await page.locator(".peer-bar").evaluateAll((items) => items.map((bar) =>
        ({ ticker: bar.children[0].textContent!, value: bar.children[2].textContent!, width: bar.querySelector("i")!.getBoundingClientRect().width })));
      expect(bars.map(({ ticker, value }) => ({ ticker, value }))).toEqual(rows.filter((row) => !row.withheld).map(({ ticker, value }) => ({ ticker, value })));
      expect(bars.every(({ width }) => width > 0)).toBe(true);
      for (const row of rows.filter(({ withheld }) => withheld)) {
        await expect(page.locator(".peer-excluded")).toContainText(`${row.ticker} (${row.value})`);
      }
    }
  });

  test("funding inputs accept a percentage and separators and send the same values", async ({ page }) => {
    await page.goto("/funding");
    await expect(page.getByLabel("Principal in USD")).toHaveValue("100,000,000");
    const sent = page.waitForRequest((request) => request.method() === "POST");
    await page.getByRole("button", { name: "Calculate scenario" }).click();
    expect((await sent).postDataJSON()).toMatchObject({ principal_usd: "100000000", repricing_share: "0.25" });
    await expect(page.locator(".scenario-value")).toHaveText("$250,000.00");
    await page.getByLabel("Share repricing (%)").fill("150");
    await page.getByRole("button", { name: "Calculate scenario" }).click();
    await expect(page.getByText("Enter the share repricing as a percentage from 0 to 100.")).toBeVisible();
    await page.goto("/research-tools");
    await expect(page.getByRole("heading", { name: "Research Tools", level: 1, exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Calculate funding" }).click();
    await page.getByRole("button", { name: "Run tool" }).click();
    await expect(page.locator(".research-tool-value")).toHaveText("$250,000.00");
  });

  test("reporting view and period type still change the address", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".issuer h2")).toBeVisible();
    await chooseFilter(page, "Annual");
    await expect(page).toHaveURL(/duration=annual/);
    await chooseFilter(page, "Filed by date");
    await expect(page).toHaveURL(/mode=filed_by/);
  });
});
