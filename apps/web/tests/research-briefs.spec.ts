import { expect, test } from "@playwright/test";

const enabled = process.env.FILING_TEST_RESEARCH_TOOLS === "1";

test("research brief kill switch hides the preview", async ({ request }) => {
  test.skip(enabled, "Requires research tools off");
  expect((await request.get("/workspace/research-briefs")).status()).toBe(404);
});

test("briefs replay a cited annual comparative across two companies", async ({ page, baseURL }) => {
  test.skip(!enabled, "Requires local research tools and v0006");
  await page.goto("/workspace/research-briefs");
  await expect(page).toHaveURL(/\/workspace$/);
  const account = await page.request.post("/workspace/api/sign-up/email", {
    headers: { Origin: baseURL! },
    data: { name: "Brief browser test", email: `research-brief-${Date.now()}@example.test`, password: "local-brief-proof-102!" },
  });
  expect(account.ok()).toBeTruthy();
  await page.goto("/workspace/research-briefs");
  await expect(page.locator("form.research-tool-form")).toHaveAttribute("method", "post");
  await page.getByLabel(/ROK ·/).check();
  await page.getByLabel(/ITW ·/).check();
  await page.getByLabel("Metric", { exact: true }).selectOption("cash_capex");
  await page.getByLabel("Reporting period").selectOption("annual");
  await page.getByLabel("Fiscal year (optional)").fill("2024");
  await page.getByLabel("Filed by (optional)").fill("2025-12-01");
  await page.getByLabel("Compare to earlier cutoff (optional)").fill("2025-10-01");
  await page.getByRole("button", { name: "Build brief" }).click();
  const results = page.getByRole("region", { name: "Cited research brief" });
  const rockwell = results.locator("article").filter({ has: page.getByRole("heading", { name: /ROK/ }) });
  await expect(rockwell.getByText("$225,000,000.00", { exact: true })).toBeVisible();
  await expect(rockwell.getByText("Earlier value $224,700,000.00")).toBeVisible();
  await expect(rockwell.getByText(/Change \$300,000\.00/)).toBeVisible();
  await expect(rockwell.getByRole("link", { name: "0001024478-25-000116" }).first()).toBeVisible();
  await expect(rockwell.getByRole("link", { name: "0001024478-24-000107" })).toBeVisible();
  await expect(results.getByRole("heading", { name: /ITW/ })).toBeVisible();
  await expect(results.getByText("Local evidence synthesis")).toBeVisible();
  expect(new URL(page.url()).search).toBe("");
});
