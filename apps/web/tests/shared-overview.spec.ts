import { expect, test } from "@playwright/test";

const enabled = process.env.FILING_TEST_SHARED_OVERVIEW === "1";

test("restores each market's filters and keeps the U.S. archived Overview working", async ({ page }) => {
  test.skip(!enabled, "Requires the isolated shared Overview and roster");
  await page.goto("/overview?mode=platform_snapshot&dataset_version=v0004");
  const market = page.getByRole("navigation", { name: "Filing market" });
  const switchTo = (name: string) => market.getByRole("link", { name, exact: true }).click();
  await expect(page.getByLabel("Published dataset")).toHaveValue("v0004");
  await expect(page.locator(".cohort-card")).toHaveCount(6);
  await expect(page.locator(".cohort-card").first()).toContainText("Free cash flow");

  await switchTo("Japan");
  await expect(page).toHaveURL(/\/overview\?market=jp$/);
  await expect(page.getByLabel("Japan dataset", { exact: true })).toHaveValue("jp-v0003");
  await expect(page.getByLabel("Filed by (Tokyo)")).toHaveValue("2026-06-24");
  await expect(page.locator(".cohort-card")).toHaveCount(4);
  await page.getByLabel("Filed by (Tokyo)").fill("2026-06-23");
  await page.getByRole("button", { name: "Apply cutoff" }).click();
  await expect(page).toHaveURL(/filed_by=2026-06-23/);
  const minebea = page.getByRole("article").filter({ hasText: "TSE 6479" });
  await expect(minebea).toContainText("Annual filing unavailable at this cutoff");
  await expect(minebea.locator("dl")).toHaveCount(0);
  await expect(page.getByLabel("Published dataset")).toHaveCount(0);

  await switchTo("United States");
  await expect(page.getByLabel("Published dataset")).toHaveValue("v0004");
  await expect(page.locator(".cohort-card")).toHaveCount(6);
  await expect(page.getByLabel("Filed by (Tokyo)")).toHaveCount(0);
  await switchTo("Japan");
  await expect(page.getByLabel("Filed by (Tokyo)")).toHaveValue("2026-06-23");
  await expect(minebea).toContainText("Annual filing unavailable at this cutoff");
  await expect(page.getByRole("link", { name: "Overview", exact: true })).toHaveAttribute("href", /filed_by=2026-06-23/);
});

test("links all four cards to the same pinned filing comparison and works on mobile", async ({ page }) => {
  test.skip(!enabled, "Requires the isolated shared Overview and roster");
  const overview = "/overview?market=jp&dataset_version=jp-v0003&period_end=2026-03-31&filed_by=2026-06-24";
  const evidence = [
    { ticker: "6501", amount: "1,668,061", pdf: /hitachi\./ },
    { ticker: "7011", amount: "942,619", pdf: /mhi\.com/ },
    { ticker: "6503", amount: "575,993", pdf: /mitsubishielectric\.co\.jp/ },
    { ticker: "6479", amount: "94,850", pdf: /minebeamitsumi\.com/ },
  ];
  await page.setViewportSize({ width: 390, height: 844 });
  for (const issuer of evidence) {
    await page.goto(overview);
    const card = page.getByRole("article").filter({ hasText: "TSE " + issuer.ticker });
    await expect(card).toContainText(issuer.amount);
    await card.getByRole("link", { name: "View filing evidence for " + issuer.ticker }).click();
    await expect(page).toHaveURL(new RegExp("/international/japan\\?dataset_version=jp-v0003&period_end=2026-03-31&filed_by=2026-06-24#issuer-" + issuer.ticker + "$"));
    await expect(page.locator("#issuer-" + issuer.ticker).getByRole("link")).toHaveAttribute("href", issuer.pdf);
    await expect(page.getByRole("table").getByRole("link", { name: new RegExp("Operating cash flow evidence, " + issuer.amount) }))
      .toHaveAttribute("href", /#page=\d+$/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.getByRole("link", { name: "Back to Japan Overview" }).click();
    await expect(page.getByLabel("Filed by (Tokyo)")).toHaveValue("2026-06-24");
  }
  await page.goto("/overview?market=jp&dataset_version=jp-v0002&period_end=2025-03-31&filed_by=2025-07-31");
  await expect(page.locator(".cohort-card")).toHaveCount(2);
  await page.getByRole("link", { name: "View filing evidence for 6501" }).click();
  await expect(page.getByRole("link", { name: "Amended Jul 31, 2025" })).toHaveAttribute("href", /S100WFSJ\.pdf#page=2$/);
});

test("does not substitute U.S. values for an invalid Japan selection", async ({ page }) => {
  test.skip(!enabled, "Requires the isolated shared Overview and roster");
  await page.goto("/overview?market=jp&filed_by=2026-06-25");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Choose one valid cutoff");
  await expect(page.locator(".cohort-card")).toHaveCount(0);
  await page.getByRole("link", { name: "Open the active Japan dataset" }).click();
  await expect(page.locator(".cohort-card")).toHaveCount(4);
});
