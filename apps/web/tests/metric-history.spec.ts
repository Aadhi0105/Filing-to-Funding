import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

const itw = "/?company=0000049826&duration=quarter&period=2026-2";
const pinned = "&mode=platform_snapshot&dataset_version=v0006";
type Body = {
  context: { dataset_version: string };
  series: Record<string, unknown>[];
  history?: { metric: string; unit: string; points: Record<string, unknown>[]; sources: Record<string, unknown>[] };
};

const chartMetric = (page: Page) => page.getByLabel("Chart metric", { exact: true });
const rows = (page: Page) => page.getByTestId("chart-data-row");
const summary = (page: Page) => page.locator(".chart-summary");
const evidence = (page: Page) => page.locator("#filing-evidence");
const canvas = (page: Page) => page.getByTestId("metric-chart").locator("canvas");
const heading = (page: Page, name: string) => page.getByRole("heading", { name: `${name} history`, exact: true });

function analysisResponse(page: Page, metric: string) {
  return page.waitForResponse((response) =>
    response.url().includes("/analysis?") && response.url().includes(`history_metric=${metric}`) && response.ok());
}

async function csvRows(page: Page) {
  const event = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export CSV" }).click();
  const [header, ...lines] = (await readFile(await (await event).path(), "utf-8")).trim().split(/\r?\n/).map((line) => line.split(","));
  return lines.map((line) => Object.fromEntries(header.map((key, index) => [key, line[index]])));
}

/** Change a real response so states absent from the published data can be checked. */
async function changeHistory(page: Page, change: (body: Body) => void) {
  await page.route("**/analysis?*", async (route) => {
    const response = await route.fetch();
    const body = await response.json() as Body;
    change(body);
    await route.fulfill({ response, json: body });
  });
}

test("switches metrics with the same chart table, evidence, export, and shared link", async ({ page }) => {
  await page.goto(itw + pinned);
  await expect(heading(page, "Free cash flow")).toBeVisible();
  await expect(chartMetric(page)).toHaveValue("free_cash_flow");
  const loaded = analysisResponse(page, "fcf_margin");
  await chartMetric(page).selectOption("fcf_margin");
  const history = (await (await loaded).json() as Body).history!;
  await expect(heading(page, "FCF margin")).toBeVisible();
  await expect(page.locator(".chart-panel")).toContainText("Quarter · Percent");
  await expect(page.locator(".chart-badge")).toContainText("v0006 · through Nov 19, 2026");
  await expect(page).toHaveURL(/metric=fcf_margin/);
  await expect(canvas(page)).toHaveCount(1);
  await expect(evidence(page)).toContainText("FCF margin · FY2026 Q2 · v0006");

  await page.getByText("View chart data", { exact: true }).click();
  await expect(rows(page)).toHaveCount(history.points.length);
  const values = await rows(page).locator("[data-value]").evaluateAll((cells) => cells.map((cell) => cell.getAttribute("data-value")));
  expect(values).toEqual(history.points.map(({ value }) => value ?? ""));
  await expect(rows(page).last()).toContainText("14.671%");

  const exported = (await csvRows(page)).filter(({ section }) => section === "metric_history");
  expect(exported.map(({ metric, unit, value }) => [metric, unit, value]))
    .toEqual(values.map((value) => ["fcf_margin", "fraction", value]));
  expect(new Set(exported.map(({ dataset_version }) => dataset_version))).toEqual(new Set(["v0006"]));

  await page.reload();
  await expect(heading(page, "FCF margin")).toBeVisible();
  await expect(chartMetric(page)).toHaveValue("fcf_margin");
});

test("keeps the metric through period, cutoff, and version changes", async ({ page }) => {
  await page.goto(itw + "&mode=filed_by&filed_by=2026-08-05&metric=fcf_margin");
  await page.getByText("View chart data", { exact: true }).click();
  await expect(summary(page)).toContainText("8 of 9 periods have a value.");
  await expect(rows(page).last()).toContainText("Missing compatible inputs");
  await expect(page.locator(".chart-badge")).toContainText("filed by Aug 5, 2026");
  await page.getByLabel("Filed by date", { exact: true }).fill("2026-08-06");
  await expect(summary(page)).toContainText("9 of 9 periods have a value.");
  await expect(heading(page, "FCF margin")).toBeVisible();

  await page.getByRole("button", { name: "Trailing 12 months" }).click();
  await expect(page.locator(".chart-panel")).toContainText("Trailing 12 months · Percent");
  await page.getByRole("button", { name: "Platform snapshot" }).click();
  await page.getByLabel("Snapshot version").selectOption("v0001");
  await expect(page.locator(".chart-badge")).toContainText("v0001");
  await expect(heading(page, "FCF margin")).toBeVisible();
  await expect(page).toHaveURL(/dataset_version=v0001.*metric=fcf_margin/);
});

test("shows the filing evidence for a point chosen in the table or chart", async ({ page }) => {
  await page.goto(itw + pinned + "&metric=current_ratio");
  await page.getByText("View chart data", { exact: true }).click();
  const earlier = rows(page).nth(2);
  const link = earlier.getByRole("link").first();
  await expect(link).toHaveAttribute("href", /https:\/\/www\.sec\.gov\/Archives\/edgar\/data\//);
  const accession = (await link.textContent())!;
  const button = earlier.getByRole("button");
  await button.focus();
  await page.keyboard.press("Enter");
  await expect(button).toHaveAttribute("aria-pressed", "true");
  await expect(evidence(page)).toContainText("Current ratio · FY2024 Q4 · v0006");
  await expect(evidence(page).getByRole("link").first()).toHaveText(accession);

  const box = (await canvas(page).boundingBox())!;
  await canvas(page).click({ position: { x: 68 + (box.width - 92) * 0.5 / 9, y: box.height / 2 } });
  await expect(evidence(page)).toContainText("Current ratio · FY2024 Q2 · v0006");
  await expect(rows(page).first().getByRole("button")).toHaveAttribute("aria-pressed", "true");

  await page.getByLabel("Fiscal period", { exact: true }).selectOption("2026-1");
  await expect(evidence(page)).toContainText("Current ratio · FY2026 Q1 · v0006");
  await expect(page.locator('.chart-details [aria-pressed="true"]')).toHaveCount(0);
});

test("explains one-point and empty charts", async ({ page }) => {
  await page.goto("/?company=0000091142&duration=annual&period=2024-0&metric=fcf_margin" + pinned);
  await expect(summary(page)).toContainText(/^1 of \d periods has a value\./);
  await expect(canvas(page)).toBeVisible();
  await chartMetric(page).selectOption("borrowing_debt");
  await expect(summary(page)).toContainText(/^0 of \d periods have a value\./);
  await expect(page.locator(".chart-empty")).toContainText("Borrowing debt is unavailable for these periods.");
  await expect(page.locator(".chart-empty")).toContainText("Borrowing debt not mapped for this company");
  await expect(canvas(page)).toHaveCount(0);
  await expect(page.locator(".chart-panel")).toContainText("Annual · balance at period end · USD millions");
});

test("a late response cannot replace the latest metric", async ({ page }) => {
  await page.goto(itw + pinned);
  await expect(heading(page, "Free cash flow")).toBeVisible();
  let release = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/analysis?*history_metric=cash_ratio*", async (route) => {
    await held;
    await route.continue().catch(() => {});
  });
  await chartMetric(page).selectOption("cash_ratio");
  await expect(summary(page)).toHaveText("Loading Cash ratio history…");
  await expect(canvas(page)).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveCount(0);
  await expect(page.getByTestId("metric-row").first()).toBeVisible();
  await chartMetric(page).selectOption("working_capital");
  await expect(heading(page, "Working capital")).toBeVisible();
  await expect(canvas(page)).toBeVisible();
  release();
  await page.waitForTimeout(500);
  await expect(heading(page, "Working capital")).toBeVisible();
  await expect(page).toHaveURL(/metric=working_capital/);
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveAttribute("href", /history_metric=working_capital/);
});

test("a release change during a switch asks for a refresh", async ({ page }) => {
  await page.goto(itw);
  await expect(heading(page, "Free cash flow")).toBeVisible();
  await page.route("**/analysis?*history_metric=cash_ratio*", (route) => route.fulfill({
    status: 409, json: { detail: "The active dataset changed. Refresh the view before continuing." },
  }));
  await chartMetric(page).selectOption("cash_ratio");
  await expect(page.locator(".notice.error")).toContainText("The active dataset changed.");
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveCount(0);
  await expect(canvas(page)).toHaveCount(0);
  await page.unroute("**/analysis?*history_metric=cash_ratio*");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(heading(page, "Cash ratio")).toBeVisible();
});

test("marks a reporting scope change, a debt basis change, a reported zero, and a negative value", async ({ page }) => {
  await page.goto("/?company=0000029905&duration=quarter&period=2025-2" + pinned);
  await expect(summary(page)).toContainText("The line breaks and changes color where the reporting basis changes.");
  await changeHistory(page, ({ history }) => {
    if (history?.metric !== "net_borrowing_debt") return;
    history.points = history.points.map((point, index) => ({
      ...point, status: "available", value: index === 0 ? "0" : index === 1 ? "-25000000" : "50000000",
      debt_basis: index < 4 ? "finance_leases_deducted" : "finance_leases_outside_debt",
    }));
  });
  await chartMetric(page).selectOption("net_borrowing_debt");
  await expect(summary(page)).toContainText("9 of 9 periods have a value. The line breaks");
  await page.getByText("View chart data", { exact: true }).click();
  await expect(rows(page).nth(0).locator("[data-value]")).toHaveText("$0");
  await expect(rows(page).nth(1).locator("[data-value]")).toHaveText("−$25,000,000");
  await expect(rows(page).nth(3)).toContainText("Finance leases deducted from debt");
  await expect(rows(page).nth(4)).toContainText("Finance leases reported outside debt");
});

test("keeps the free cash flow chart when the API has no metric history", async ({ page }) => {
  await changeHistory(page, (body) => { delete body.history; });
  await page.goto(itw + pinned + "&metric=cash_ratio");
  await expect(heading(page, "Free cash flow")).toBeVisible();
  await expect(canvas(page)).toBeVisible();
  await expect(chartMetric(page)).toHaveCount(0);
  await expect(page).not.toHaveURL(/metric=/);
  await page.getByText("View chart data", { exact: true }).click();
  await expect(rows(page).last().locator("[data-value]")).toHaveAttribute("data-value", "631000000");
  await expect(page.getByRole("link", { name: "Export CSV" })).not.toHaveAttribute("href", /history_metric/);
});

test("works by keyboard on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(itw + pinned);
  await chartMetric(page).focus();
  // Arrow keys open the native menu on macOS. Typing a letter selects a match on every platform.
  await page.keyboard.press("o");
  await expect(heading(page, "Operating cash flow")).toBeVisible();
  await expect(chartMetric(page)).toBeFocused();
  await page.locator(".chart-details summary").focus();
  await page.keyboard.press("Enter");
  await expect(rows(page).last()).toBeVisible();
  await rows(page).last().getByRole("button").scrollIntoViewIfNeeded();
  await expect(rows(page).last().locator("[data-value]")).toBeInViewport({ ratio: 0.99 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
