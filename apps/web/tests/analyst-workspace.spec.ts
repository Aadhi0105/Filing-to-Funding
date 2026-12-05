import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

const pilotEnabled = process.env.FILING_TEST_ANALYST_WORKSPACE === "1";
const password = "local-test-password-7B!";

async function register(page: Page, email: string) {
  await page.goto("/workspace");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "My workspace" })).toBeVisible();
}

async function rename(page: Page, name: string) {
  await page.getByLabel("Workspace name").fill(name);
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Workspace name saved." })).toBeVisible();
  await expect(page.getByRole("heading", { name })).toBeVisible();
}

test("default public configuration keeps analyst accounts disabled", async ({ page, request }) => {
  test.skip(pilotEnabled, "Requires the ordinary app configuration");
  await page.goto("/overview");
  await expect(page.getByRole("link", { name: "Private Workspace" })).toHaveCount(0);
  expect((await request.get("/workspace")).status()).toBe(404);
  expect((await request.post("/workspace/api/sign-up/email", { data: {} })).status()).toBe(404);
});

test("accounts can return to their own workspace and sign out", async ({ browser, page, request }) => {
  test.skip(!pilotEnabled, "Requires the local analyst database and enabled workspace");
  const firstEmail = `workspace-one-${Date.now()}@example.test`;
  const secondEmail = firstEmail.replace("one-", "two-");
  const guest = await request.get("/workspace");
  expect(guest.headers()["cache-control"]).toContain("no-store");
  expect(await guest.text()).not.toContain(firstEmail);
  expect((await request.post("/workspace/api/sign-up/email", {
    headers: { Origin: "http://example.test" }, data: {},
  })).status()).toBe(403);
  await page.goto("/overview");
  await expect(page.getByRole("link", { name: "Private Workspace" })).toBeVisible();

  await register(page, firstEmail);
  const session = (await page.context().cookies()).find((cookie) => cookie.name.endsWith("session_token"));
  expect(session).toMatchObject({ httpOnly: true, path: "/workspace", sameSite: "Lax" });
  await page.getByLabel("Workspace name").fill("   ");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByText("Enter a workspace name with 1 to 80 characters.", { exact: true })).toBeVisible();
  await rename(page, "First analyst");
  await page.reload();
  await expect(page.getByRole("heading", { name: "First analyst" })).toBeVisible();

  const other = await browser.newContext();
  try {
    const second = await other.newPage();
    await register(second, secondEmail);
    await expect(second.getByText("First analyst")).toHaveCount(0);
    await rename(second, "Second analyst");

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await page.reload();
    await expect(page.getByText("First analyst")).toHaveCount(0);

    await page.getByLabel("Email").fill(firstEmail);
    await page.getByLabel("Password").fill("wrong-test-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText("Sign-in failed. Check your email and password.", { exact: true })).toBeVisible();
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByRole("heading", { name: "First analyst" })).toBeVisible();
    await expect(page.getByText("Second analyst")).toHaveCount(0);
    await second.reload();
    await expect(second.getByRole("heading", { name: "Second analyst" })).toBeVisible();
  } finally {
    await other.close();
  }
});

async function startResearchSession(page: Page, email: string) {
  await page.goto("/workspace");
  const response = await page.request.post("/workspace/api/sign-up/email", {
    headers: { Origin: new URL(page.url()).origin },
    data: { name: "Research test", email, password },
  });
  expect(response.ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByRole("heading", { name: "My workspace" })).toBeVisible();
}

test("watchlists and pinned comparisons persist within one account", async ({ browser, page }) => {
  test.skip(!pilotEnabled || process.env.FILING_TEST_WORKSPACE_RESEARCH !== "1",
    "Requires the local analyst database and the v0006 research service");
  const firstEmail = `research-one-${Date.now()}@example.test`;
  await startResearchSession(page, firstEmail);

  const watchlists = page.getByRole("region", { name: "Watchlists" });
  await watchlists.getByLabel("Watchlist name").fill("Local peer group");
  await watchlists.getByRole("checkbox", { name: /AOS/ }).check();
  await watchlists.getByRole("checkbox", { name: /ITW/ }).check();
  await watchlists.getByRole("button", { name: "Save watchlist" }).click();
  await expect(watchlists.getByRole("heading", { name: "Local peer group" })).toBeVisible();
  await expect(watchlists.getByRole("checkbox", { name: /AOS/ })).not.toBeChecked();
  await page.reload();
  await expect(watchlists.getByRole("heading", { name: "Local peer group" })).toBeVisible();
  await watchlists.getByRole("link", { name: "Edit" }).click();
  await expect(watchlists.getByRole("heading", { name: "Edit watchlist" })).toBeVisible();
  await watchlists.getByLabel("Watchlist name").fill("Quarterly peers");
  await watchlists.getByRole("checkbox", { name: /IEX/ }).check();
  await watchlists.getByRole("button", { name: "Save watchlist" }).click();
  await expect(watchlists.getByRole("heading", { name: "Quarterly peers" })).toBeVisible();

  await watchlists.getByRole("link", { name: "Use in comparison" }).click();
  const comparisons = page.getByRole("region", { name: "Saved comparisons", exact: true });
  await expect(comparisons.getByRole("checkbox", { name: /IEX/ })).toBeChecked();
  await comparisons.getByLabel("Comparison name").fill("Quarterly review");
  await comparisons.getByLabel("Published dataset").selectOption("v0006");
  await comparisons.getByRole("button", { name: "Save comparison" }).click();

  const replay = page.getByRole("region", { name: "Saved comparison results" });
  await expect(replay.getByRole("heading", { name: "Quarterly review" })).toBeVisible();
  await expect(replay.getByText("v0006", { exact: false })).toBeVisible();
  await expect(replay.getByRole("row")).toHaveCount(4);
  await expect(replay.getByRole("row", { name: /AOS/ })).toContainText("$162.9M");
  const savedUrl = page.url();
  await page.reload();
  await expect(replay.getByRole("row", { name: /AOS/ })).toContainText("$162.9M");

  const outsider = await browser.newContext();
  try {
    const second = await outsider.newPage();
    await startResearchSession(second, firstEmail.replace("one-", "two-"));
    await second.goto(savedUrl);
    await expect(second.getByText("This saved comparison is unavailable.")).toBeVisible();
    await expect(second.getByRole("heading", { name: "Quarterly peers" })).toHaveCount(0);
    await expect(second.getByRole("heading", { name: "Quarterly review" })).toHaveCount(0);
  } finally {
    await outsider.close();
  }

  await watchlists.getByRole("button", { name: "Remove Quarterly peers" }).click();
  await watchlists.getByRole("button", { name: "Confirm removal" }).click();
  await expect(watchlists.getByRole("heading", { name: "Quarterly peers" })).toHaveCount(0);
  await expect(replay.getByRole("row", { name: /AOS/ })).toContainText("$162.9M");
  await comparisons.getByRole("button", { name: "Remove Quarterly review" }).click();
  await comparisons.getByRole("button", { name: "Confirm removal" }).click();
  await expect(replay.getByText("This saved comparison is unavailable.")).toBeVisible();
});

test("saves and exports a private versioned funding calculation", async ({ browser, page }) => {
  test.skip(!pilotEnabled || process.env.FILING_TEST_WORKSPACE_RESEARCH !== "1", "Requires local workspace and research services");
  const email = `funding-one-${Date.now()}@example.test`;
  await startResearchSession(page, email);
  await page.getByRole("link", { name: "Saved funding scenarios" }).click();
  await page.getByLabel("Rate shock (bps)").fill("-100");
  await page.getByRole("button", { name: "Calculate scenario" }).click();
  await page.getByLabel("Scenario name").fill("Downside rate test");
  await page.getByRole("button", { name: "Save scenario" }).click();
  await expect(page.getByRole("heading", { name: "Downside rate test" })).toBeVisible();
  await expect(page.getByText(/Saved calculation · Dataset v0006/)).toBeVisible();
  const url = page.url();
  await page.reload();
  await expect(page.getByText("-$250,000.00").first()).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  const csv = await readFile(await (await downloading).path(), "utf8");
  expect(csv).toContain('"snapshot_id"');
  expect(csv).toContain('"-100","-250000",');
  expect(csv).toContain('"v0006"');

  const outsider = await browser.newContext();
  try {
    const second = await outsider.newPage();
    await startResearchSession(second, email.replace("one-", "two-"));
    await second.goto(url);
    await expect(second.getByText("This saved scenario is unavailable.")).toBeVisible();
  } finally {
    await outsider.close();
  }
});

test("alerts require opt-in and baseline the current reviewed dataset", async ({ page }) => {
  test.skip(!pilotEnabled || process.env.FILING_TEST_WORKSPACE_RESEARCH !== "1", "Requires local workspace and research services");
  await startResearchSession(page, `alerts-opt-in-${Date.now()}@example.test`);
  const list = page.getByRole("region", { name: "Watchlists" });
  await list.getByLabel("Watchlist name").fill("Filing alerts test");
  await list.getByRole("checkbox", { name: /AOS/ }).check();
  await list.getByRole("button", { name: "Save watchlist" }).click();
  await expect(list.getByRole("heading", { name: "Filing alerts test" })).toBeVisible();
  await page.getByRole("link", { name: "Research alerts" }).click();
  await expect(page.getByText("Alerts are off.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Check for updates" })).toHaveCount(0);
  await page.getByLabel("Watchlist to follow").selectOption({ label: "Filing alerts test" });
  await page.getByRole("button", { name: "Enable alerts" }).click();
  await expect(page.getByText("Alerts on · Checked through v0006")).toBeVisible();
  await expect(page.getByText("No new reviewed snapshot since the last check.")).toBeVisible();
  await expect(page.getByText("No alerts yet.")).toBeVisible();
  await page.getByRole("button", { name: "Turn off alerts" }).click();
  await expect(page.getByText("Alerts are off.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Check for updates" })).toHaveCount(0);
});
