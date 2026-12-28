import { expect, test } from "@playwright/test";

const route = "/international/japan";
const enabled = process.env.FILING_TEST_JAPAN_PILOT === "1";

test("the Japan pilot starts only in an enabled build", async ({ request }) => {
  test.skip(enabled, "Requires the default build without the Japan pilot");
  expect((await request.get(route)).status()).toBe(404);
});

test("the Japan pilot replays issuer filings and the JGB release day", async ({ page }) => {
  test.skip(!enabled, "Requires the enabled Japan pilot");
  await page.goto(route + "?dataset_version=jp-v0001&filed_by=2026-03-31");
  const comparison = page.getByRole("table");
  const cutoff = page.getByLabel("Filed by (Tokyo)");
  const apply = page.getByRole("button", { name: "Apply cutoff" });
  await expect(comparison.getByText("Unavailable at this cutoff")).toHaveCount(2);
  await expect(page.getByText("The year-end yields were unavailable at this cutoff.")).toBeVisible();

  await cutoff.fill("2026-04-01");
  await apply.click();
  await expect(page.getByText("2.366%", { exact: true })).toBeVisible();
  await expect(comparison.getByText("Unavailable at this cutoff")).toHaveCount(2);

  await cutoff.fill("2026-06-22");
  await apply.click();
  await expect(comparison.getByText("1,323,480", { exact: true })).toBeVisible();
  await expect(comparison.getByText("Unavailable at this cutoff")).toHaveCount(1);
  await expect(comparison.getByText("1,334,874", { exact: true })).toHaveCount(0);

  await cutoff.fill("2026-06-24");
  await apply.click();
  await expect(comparison.getByText("1.10×", { exact: true })).toBeVisible();
  await expect(comparison.getByText("1.28×", { exact: true })).toBeVisible();
  await expect(comparison.getByRole("link", { name: /Mitsubishi Heavy.*Operating cash flow evidence/ }))
    .toHaveAttribute("href", /mhi\.com\/.*#page=89$/);
  await expect(page.getByText(/associated liabilities/)).toBeVisible();

  await page.goto(route + "?dataset_version=jp-v0001&filed_by=2026-06-31");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Choose one valid cutoff");
  await expect(comparison).toHaveCount(0);
});

test("selects reviewed Japan versions and years without mixing cutoff windows", async ({ page }) => {
  test.skip(process.env.FILING_TEST_JAPAN_DATASETS !== "1", "Requires the Japan catalog and reviewed candidate");
  await page.goto(route + "?dataset_version=jp-v0001");
  const versions = page.getByLabel("Japan dataset", { exact: true });
  const years = page.getByLabel("Reporting year", { exact: true });
  const cutoff = page.getByLabel("Filed by (Tokyo)", { exact: true });
  const comparison = page.getByRole("table");
  await expect(versions).toHaveValue("jp-v0001");
  await expect(years).toHaveValue("2026-03-31");
  await versions.selectOption("jp-v0002");
  await expect(versions).toHaveValue("jp-v0002");
  await years.selectOption("2025-03-31");
  await expect(page).toHaveURL(/dataset_version=jp-v0002&period_end=2025-03-31/);
  await expect(cutoff).toHaveValue("2025-07-31");
  await expect(comparison.getByText("866,242", { exact: true })).toBeVisible();
  await expect(comparison.getByRole("link", { name: "Amended Jul 31, 2025" }))
    .toHaveAttribute("href", /S100WFSJ\.pdf#page=2$/);

  await cutoff.fill("2025-06-25");
  await page.getByRole("button", { name: "Apply cutoff" }).click();
  await expect(comparison.getByText("Unavailable at this cutoff", { exact: true })).toHaveCount(1);
  await expect(comparison.getByRole("link", { name: /Hitachi.*Cash and cash equivalents evidence/ }))
    .toHaveAttribute("href", /S100W56G\.pdf#page=111$/);
  await expect(comparison.getByText("Amended Jul 31, 2025")).toHaveCount(0);

  await versions.selectOption("jp-v0001");
  await expect(years).toHaveValue("2026-03-31");
  await expect(cutoff).toHaveValue("2026-06-24");
  await expect(comparison.getByText("1,323,480", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Company Explorer", exact: true })).toHaveAttribute("href", "/");
});

test("charts each reviewed year without presenting different cutoffs as one view", async ({ page }) => {
  test.skip(process.env.FILING_TEST_JAPAN_DATASETS !== "1", "Requires the Japan catalog and reviewed candidate");
  await page.goto(route + "?dataset_version=jp-v0002");
  const panel = page.getByRole("region", { name: "Operating cash flow by year", exact: true }).first();
  const rows = page.getByTestId("japan-history-row");
  await expect(panel).toBeVisible();
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("¥1,172,240M");
  await expect(rows.nth(0)).toContainText("Jul 31, 2025");
  await expect(rows.nth(0)).toContainText("Earlier than the selected cutoff");
  await expect(rows.nth(1)).toContainText("¥1,668,061M");
  await expect(rows.nth(1)).not.toContainText("Earlier than the selected cutoff");
  await expect(page.getByText(/Mar 2025 filings were reviewed only through Jul 31, 2025/)).toBeVisible();
  await expect(page.getByTestId("metric-chart")).toHaveCount(1);
  await expect(rows.nth(1).getByRole("link")).toHaveAttribute("href", /#page=118$/);

  await page.getByLabel("Company", { exact: true }).selectOption("7011");
  await page.getByLabel("Chart metric", { exact: true }).selectOption("current_ratio");
  await expect(rows.nth(1)).toContainText("1.2767×");
  await expect(rows.nth(1).getByRole("link")).toHaveCount(2);

  await page.goto(route + "?dataset_version=jp-v0002&period_end=2025-03-31&filed_by=2025-06-25");
  await expect(rows.nth(0)).toContainText("¥1,172,240M");
  await expect(rows.nth(1)).toContainText("Year not ended at this cutoff");
  await page.getByLabel("Company", { exact: true }).selectOption("7011");
  await expect(rows.nth(0)).toContainText("Not filed by this cutoff");
  await expect(page.getByTestId("metric-chart")).toHaveCount(0);

  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
