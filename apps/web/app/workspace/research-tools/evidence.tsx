import type { ReactNode } from "react";
import { peerMetrics } from "../../peer-settings";

export const metricLabels: Record<string, string> = {
  ...peerMetrics, operating_cash_flow: "Operating cash flow", cash_capex: "Cash capital expenditure",
  cash_ratio: "Cash ratio", fcf_margin: "Free cash flow margin", cash_conversion: "Cash conversion",
};

export const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });

export function valueLabel(value: string | null, unit: string) {
  if (value === null) return "Unavailable";
  if (unit === "USD") return dollars.format(Number(value));
  if (unit === "x") return `${value}×`;
  if (unit === "fraction") return new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 2 }).format(Number(value));
  return `${value} ${unit}`;
}

export function EvidenceLink({ url, children }: { url: string | null; children: ReactNode }) {
  try {
    const source = new URL(url ?? "");
    const sec = ["sec.gov", "www.sec.gov"].includes(source.hostname) && source.pathname.startsWith("/Archives/");
    const treasury = ["home.treasury.gov", "www.treasury.gov", "treasury.gov"].includes(source.hostname);
    if (source.protocol === "https:" && !source.username && !source.password && (sec || treasury)) {
      return <a href={source.href} className="text-button" target="_blank" rel="noreferrer">{children}</a>;
    }
  } catch {
    // Keep invalid provenance as plain text.
  }
  return <span>{children}</span>;
}
