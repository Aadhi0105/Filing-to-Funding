import { expect, test, type Page } from "@playwright/test";
import { chooseFilter } from "./layout";

const checked = "2026-12-27T00:15:00Z"; // 19:15 New York on 26 December

const coverageStatus = (page: Page) => page.getByRole("status").filter({ hasText: "Showing verified dataset" });

/** Show the published release as if a coverage record had extended it. */
async function extend(page: Page, coverage: string | null, refresh: Record<string, unknown> = {}) {
  await page.route("**/api/v1/**", async (route) => {
    const response = await route.fetch();
    if (!response.headers()["content-type"]?.includes("json")) return route.fulfill({ response });
    const json = await response.json();
    if (route.request().url().endsWith("/datasets")) {
      const active = json.versions.find((entry: { version: string }) => entry.version === json.active_version);
      active.verified_through = coverage;
      Object.assign(json.refresh, {
        source_status: "review_required", source_success_at: checked, source_check_overdue: false,
        publication_status: "ok", filing_coverage_stale: false, treasury_coverage_stale: true,
        filings_awaiting_review: 0, treasury_available_through: "2026-12-24", coverage_outcome: "extended", ...refresh,
      });
    } else if (json.context && json.context.mode !== "platform_snapshot") {
      json.context.verified_through = coverage;
    }
    return route.fulfill({ response, json });
  });
}

test.afterEach(({ page }) => page.unrouteAll({ behavior: "ignoreErrors" }));

test("quiet-day coverage moves the filing dates and leaves Treasury and archives alone", async ({ page }) => {
  await extend(page, "2026-12-24");
  await page.goto("/?cik=0000049826");
  const status = coverageStatus(page);
  await expect(status).toContainText("SEC filings verified through Dec 24, 2026");
  await expect(status).toContainText("Treasury rates through Nov 19, 2026");
  await expect(status).toContainText("Last checked Dec 26, 2026, 7:15 PM New York");
  await expect(status).toContainText("New Treasury rates are awaiting review.");
  await expect(status).not.toContainText("SEC coverage ends");
  await expect(page.getByLabel("Selected company", { exact: true })).toContainText("through Dec 24, 2026");
  await chooseFilter(page, "Filed by date");
  await expect(page.getByLabel("Filed by date", { exact: true })).toHaveAttribute("max", "2026-12-24");

  await page.goto("/funding");
  await expect(page.getByText("SEC coverage through Dec 24, 2026")).toBeVisible();
  await expect(page.locator("#curve-date")).toHaveAttribute("max", "2026-11-19");

  const { active_version } = await (await page.request.get("/api/v1/datasets")).json();
  await page.goto(`/peers?mode=platform_snapshot&dataset_version=${active_version}`);
  await expect(page.getByText("SEC coverage through Nov 19, 2026")).toBeVisible();
});

test("a pending filing holds coverage and says what is waiting", async ({ page }) => {
  await extend(page, "2026-12-09", {
    coverage_outcome: "held", filings_awaiting_review: 1, filing_coverage_stale: true,
  });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/overview");
  const status = coverageStatus(page);
  await expect(status).toContainText("1 new filing is awaiting review.");
  await expect(status).toContainText("Filing coverage is on hold until a filing change is reviewed.");
  await expect(status).toContainText("SEC coverage ends Dec 9, 2026.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test("a release without a coverage record keeps its published cutoff", async ({ page }) => {
  await extend(page, null, { coverage_outcome: null, treasury_available_through: null });
  await page.goto("/overview");
  await expect(page.getByText("SEC coverage through Nov 19, 2026")).toBeVisible();
  await expect(coverageStatus(page)).toContainText("New source data is awaiting review.");
  await expect(page.getByText("SEC filings verified through")).toHaveCount(0);
});
