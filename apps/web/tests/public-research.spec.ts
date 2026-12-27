import { expect, test } from "@playwright/test";

test("a visitor can use research tools and build a cited brief", async ({ page, context, request }) => {
  test.skip(process.env.FILING_TEST_PUBLIC_RESEARCH !== "1", "Requires the public research API and v0006");
  await page.goto("/overview");
  await page.getByRole("link", { name: "Research Tools", exact: true }).click();
  await page.getByRole("button", { name: "Get a metric" }).click();
  await page.getByLabel("Published snapshot").selectOption("v0006");
  await page.getByLabel("Company").selectOption("0000091142");
  await page.getByLabel("Filed by (New York, optional)").fill("2026-10-29");
  await page.getByRole("button", { name: "Run tool" }).click();
  const result = page.getByRole("region", { name: "Tool result" });
  await expect(result.getByText("$162,900,000.00", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Research Briefs", exact: true }).click();
  await page.getByLabel("Published snapshot").selectOption("v0006");
  await page.getByLabel(/ITW ·/).check();
  await page.getByLabel(/ROK ·/).check();
  await page.getByLabel("Metric", { exact: true }).selectOption("cash_capex");
  await page.getByLabel("Reporting period").selectOption("annual");
  await page.getByLabel("Fiscal year (optional)").fill("2024");
  await page.getByLabel("Filed by (optional)", { exact: true }).fill("2025-12-01");
  await page.getByLabel("Compare to earlier cutoff (optional)").fill("2025-10-01");
  await expect(page.locator('input[name="use_model"]')).toHaveCount(0);
  await page.getByRole("button", { name: "Build brief" }).click();
  const brief = page.getByRole("region", { name: "Cited research brief" });
  await expect(brief.getByText(/Change \$300,000\.00/)).toBeVisible();
  await expect(brief.getByRole("link", { name: "0001024478-24-000107" })).toBeVisible();
  await expect(brief.getByRole("link", { name: "0001024478-25-000116" }).first()).toBeVisible();
  expect(await context.cookies()).toEqual([]);
  expect((await request.get("/workspace/research-briefs")).status()).toBe(404);
});

test("the public forms keep the site sign-in and explain an incomplete period", async ({ page, context, baseURL }) => {
  test.skip(process.env.FILING_TEST_PUBLIC_RESEARCH !== "1", "Requires the public research API");
  // A protected preview refuses requests that arrive without its cookie.
  await context.addCookies([{ name: "preview_sign_in", value: "1", url: baseURL! }]);
  const cookies: string[] = [];
  await page.route(/\/api\/v1\/research-(tools|briefs)\?/, async (route) => {
    cookies.push((await route.request().allHeaders()).cookie ?? "");
    await route.fulfill({ status: 503, json: { detail: "Stopped by the test" } });
  });

  await page.goto("/research-tools");
  const result = page.getByRole("region", { name: "Tool result" });
  await page.getByRole("button", { name: "Run tool" }).click();
  await expect(result.getByText("Stopped by the test")).toBeVisible();

  await page.goto("/research-briefs");
  const brief = page.getByRole("region", { name: "Cited research brief" });
  await page.getByLabel(/DOV ·/).check();
  await page.getByLabel(/ITW ·/).check();
  await page.getByLabel("Fiscal year (optional)").fill("2026");
  await page.getByRole("button", { name: "Build brief" }).click();
  await expect(brief.getByText("Choose a fiscal quarter for that year")).toBeVisible();
  expect(cookies).toHaveLength(1);
  await page.getByLabel("Fiscal quarter (with year)").selectOption("3");
  await page.getByRole("button", { name: "Build brief" }).click();
  await expect(brief.getByText("Stopped by the test")).toBeVisible();
  expect(cookies).toEqual(["preview_sign_in=1", "preview_sign_in=1"]);
});
