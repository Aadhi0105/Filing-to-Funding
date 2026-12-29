import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

const enabled = process.env.FILING_TEST_UK_MARKET === "1";
/** With the shared Explorer on, a card opens the company there instead of the old UK page. */
const explorer = process.env.FILING_TEST_SHARED_EXPLORER === "1";
const needsUk = "Requires the isolated UK preview";
const candidate = JSON.parse(readFileSync(join(__dirname, "../../../pipelines/uk_candidate.json"), "utf8"));
const reviewed = candidate.reviewed_through as string;

type Report = {
  lei: string; period_end: string; eligible_on: string; statutory: { url: string };
  facts: Record<string, { amount: string; page?: number }>;
};

const shown = (amount: string) => Number(amount).toLocaleString("en-US", { minimumFractionDigits: 1 });

test("the UK market is absent unless it is enabled", async ({ page, request }) => {
  test.skip(enabled, "Requires a build without the UK market");
  expect((await request.get("/international/uk")).status()).toBe(404);
  await page.goto("/overview?market=uk");
  await expect(page.getByLabel("Received by registry (London)")).toHaveCount(0);
  await page.goto("/overview?market=jp");
  await expect(page.getByText("United Kingdom", { exact: true })).toHaveCount(0);
});

for (const end of ["2025-12-31", "2024-12-31"]) {
  test(`every ${end.slice(0, 4)} card matches the reviewed dataset and its filing links`, async ({ page }) => {
    test.skip(!enabled, needsUk);
    await page.goto(`/overview?market=uk&dataset_version=uk-v0001&period_end=${end}&filed_by=${reviewed}`);
    await expect(page.locator(".cohort-card")).toHaveCount(10);
    await expect(page.getByText(/GBP millions/)).toBeVisible();
    await expect(page.getByText(/Operating cash flow is not ranked/)).toBeVisible();
    const reports = (candidate.reports as Report[]).filter((report) => report.period_end === end);
    expect(reports).toHaveLength(10);
    for (const report of reports) {
      const { ticker } = candidate.issuers[report.lei];
      const card = page.getByRole("article").filter({ hasText: "LSE " + ticker });
      await expect(card).toContainText(shown(report.facts.operating_cash_flow.amount));
      await expect(card).toContainText("Registry receipt date");
      await expect(card.getByText(/^(Deducted|Not deducted)$/)).toHaveCount(1);
      await expect(card.getByRole("link")).toHaveAttribute("href", new RegExp(`period_end=${end}&filed_by=${reviewed}` +
        (explorer ? `&company=${ticker}&market=uk$` : `#issuer-${ticker}$`)));
    }
    if (explorer) await page.goto(`/international/uk?dataset_version=uk-v0001&period_end=${end}&filed_by=${reviewed}#issuer-COST`);
    else await page.getByRole("link", { name: "View filing evidence for COST" }).click();
    await expect(page).toHaveURL(/\/international\/uk\?.*#issuer-COST$/);
    for (const report of reports) {
      const row = page.locator("#issuer-" + candidate.issuers[report.lei].ticker);
      for (const fact of Object.values(report.facts)) {
        await expect(row.getByRole("link", { name: "evidence, " + shown(fact.amount) + " GBP million" }).first())
          .toHaveAttribute("href", report.statutory.url + (fact.page ? "#page=" + fact.page : ""));
      }
    }
    await page.getByRole("link", { name: "Back to UK Overview" }).click();
    await expect(page.locator(".cohort-card")).toHaveCount(10);
  });
}

test("figures appear on the registry receipt day and the original survives a later restatement", async ({ page }) => {
  test.skip(!enabled, needsUk);
  const travis = page.getByRole("article").filter({ hasText: "LSE TPK" });
  await page.goto("/overview?market=uk&period_end=2025-12-31");
  await page.getByLabel("Received by registry (London)").fill("2026-06-08");
  await page.getByRole("button", { name: "Apply cutoff" }).click();
  await expect(travis).toContainText("Annual report unavailable at this cutoff");
  await expect(travis.locator("dl")).toHaveCount(0);
  await page.getByLabel("Received by registry (London)").fill("2026-06-09");
  await page.getByRole("button", { name: "Apply cutoff" }).click();
  await expect(travis).toContainText("Registry receipt date Jun 9, 2026");

  const evidence = "/international/uk?period_end=2024-12-31&filed_by=";
  await page.goto(evidence + "2026-06-08");
  await expect(page.locator("#issuer-TPK")).toContainText("222.5");
  await expect(page.getByText("277.4")).toHaveCount(0);
  await page.goto(evidence + "2026-06-09");
  await expect(page.locator("#issuer-TPK")).toContainText("222.5");
  await expect(page.getByRole("link", { name: "277.4", exact: true })).toBeVisible();
});

test("switching between three markets restores each market's own filters", async ({ page }) => {
  test.skip(!enabled, needsUk);
  const market = page.getByRole("navigation", { name: "Filing market" });
  const switchTo = (name: string) => market.getByRole("link", { name, exact: true }).click();
  await page.goto("/overview?mode=platform_snapshot&dataset_version=v0004");
  await expect(page.locator(".cohort-card")).toHaveCount(6);
  await switchTo("United Kingdom");
  await expect(page).toHaveURL(/\/overview\?market=uk$/);
  await page.getByLabel("Reporting year", { exact: true }).selectOption("2024-12-31");
  await expect(page).toHaveURL(/period_end=2024-12-31/);
  await page.getByLabel("Received by registry (London)").fill("2025-05-21");
  await page.getByRole("button", { name: "Apply cutoff" }).click();
  await expect(page).toHaveURL(/filed_by=2025-05-21/);
  await expect(page.locator(".cohort-card dl")).toHaveCount(3);
  await switchTo("Japan");
  await expect(page.locator(".cohort-card")).toHaveCount(4);
  await expect(page.getByLabel("Filed by (Tokyo)")).toBeVisible();
  await switchTo("United States");
  await expect(page.getByLabel("Published dataset")).toHaveValue("v0004");
  await expect(page.locator(".cohort-card")).toHaveCount(6);
  await switchTo("United Kingdom");
  await expect(page.getByLabel("Received by registry (London)")).toHaveValue("2025-05-21");
  await expect(page.locator(".cohort-card dl")).toHaveCount(3);
});

test("invalid UK selections explain the problem and never show another market's figures", async ({ page }) => {
  test.skip(!enabled, needsUk);
  for (const [query, message] of [
    ["filed_by=2026-12-29", "Choose one valid cutoff"], ["filed_by=2026-02-30", "Choose one valid cutoff"],
    ["dataset_version=uk-v9999", "Choose an available UK dataset"], ["period_end=2019-12-31", "Choose a reporting year"],
  ]) {
    await page.goto("/overview?market=uk&" + query);
    await expect(page.getByRole("main").getByRole("alert")).toContainText(message);
    await expect(page.locator(".cohort-card")).toHaveCount(0);
  }
  await page.getByRole("link", { name: "Open the active UK dataset" }).click();
  await expect(page.locator(".cohort-card")).toHaveCount(10);
});

test("the UK pages fit a phone screen", async ({ page }) => {
  test.skip(!enabled, needsUk);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const route of ["/overview?market=uk", "/international/uk"]) {
    await page.goto(route);
    await expect(page.getByLabel("Received by registry (London)")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});
