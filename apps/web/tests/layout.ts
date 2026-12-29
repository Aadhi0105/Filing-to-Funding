import type { Page } from "@playwright/test";

/** Set when the tested site uses the polished layout. */
export const polished = process.env.FILING_TEST_POLISHED_LAYOUT === "1";

/** The polished Explorer uses lists for the reporting view and period type. Otherwise they are buttons. */
export async function chooseFilter(page: Page, name: string) {
  if (!polished) return page.getByRole("button", { name }).click();
  await page.getByLabel(name.startsWith("Trailing") || name === "Annual" || name === "Quarter" ? "Period type" : "Reporting view", { exact: true })
    .selectOption({ label: name });
}

/** Period metrics shorten large amounts in the polished layout, to at most two decimals. */
export function shown(exact: string) {
  if (!polished) return exact;
  const value = Number(exact.replace(/[$,]/g, ""));
  const [amount, unit] = value >= 1e9 ? [value / 1e9, "B"] : [value / 1e6, "M"];
  return `$${Number(amount.toFixed(2))}${unit}`;
}
