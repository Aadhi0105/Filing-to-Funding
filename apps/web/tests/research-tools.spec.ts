import { expect, test } from "@playwright/test";

const enabled = process.env.FILING_TEST_RESEARCH_TOOLS === "1";

test("the public configuration hides the private research tools", async ({ page, request }) => {
  test.skip(enabled, "Requires the default public configuration");
  await page.goto("/overview");
  await expect(page.locator('a[href="/workspace/research-tools"]')).toHaveCount(0);
  expect((await request.get("/workspace/research-tools")).status()).toBe(404);
});

test("a signed-in analyst can inspect all three tools against v0006", async ({ page, baseURL }) => {
  test.skip(!enabled, "Requires the enabled local research tools");
  await page.goto("/workspace/research-tools");
  await expect(page).toHaveURL(/\/workspace$/);
  const account = await page.request.post("/workspace/api/sign-up/email", {
    headers: { Origin: baseURL! },
    data: {
      name: "Research tool browser test",
      email: `research-tool-${Date.now()}@example.test`,
      password: "local-research-proof-101!",
    },
  });
  expect(account.ok()).toBeTruthy();
  await page.goto("/workspace/research-tools");

  await expect(page.locator("form.research-tool-form")).toHaveAttribute("method", "post");
  const panel = page.getByRole("region", { name: "Tool result" });
  const run = page.getByRole("button", { name: "Run tool" });
  await page.getByLabel("Published snapshot").selectOption("v0006");
  await page.getByLabel("Company").selectOption("0000091142");
  await page.getByLabel("Filing metadata (optional)").fill("0000091142-26-000104");
  await page.getByLabel("Filed by (New York, optional)").fill("2026-10-28");
  await run.click();
  await expect(panel.getByText("No eligible evidence matched the query in this snapshot.")).toBeVisible();
  await page.getByLabel("Filed by (New York, optional)").fill("2026-10-29");
  await run.click();
  await expect(panel.getByRole("link", { name: /0000091142-26-000104/ })).toBeVisible();

  await page.getByRole("button", { name: "Get a metric" }).click();
  await page.getByLabel("Company").selectOption("0000091142");
  await run.click();
  await expect(panel.getByRole("heading", { name: /AOS.*Free cash flow/ })).toBeVisible();
  await expect(panel.getByText("$162,900,000.00", { exact: true })).toBeVisible();
  await expect(panel.getByText("v0006 · Filed by 2026-10-29")).toBeVisible();

  await page.getByRole("button", { name: "Calculate funding" }).click();
  await run.click();
  await expect(panel.getByText("$250,000.00", { exact: true })).toBeVisible();
  await panel.getByText("View tool response JSON").click();
  await expect(panel.locator("pre")).toContainText('"contract_version": "g10.1"');
  await expect(panel.locator("pre")).toContainText('"tool": "calculate_funding_scenario"');
});
