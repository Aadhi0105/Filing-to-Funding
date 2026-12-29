import type { FilingMarket } from "../overview/markets";
import type { ChartPoint } from "../metric-format";

/** One company in one market, as the shared Explorer page shows it. Each market has its own adapter. */
export type CompanyModel = {
  market: Exclude<FilingMarket, "us">;
  name: string;
  ticker: string;
  version: string;
  accounting: string;
  cutoff: string;
  selected: { end: string; label: string };
  series: MetricSeries[];
  filings: { key: string; title: string; url: string; detail?: string }[];
  filingsMissing: string;
  /** Extra rows for the selected year that are not charted. */
  extra: { label: string; value: string; detail: string }[];
  revisions: { metric: string; unit: string; original: Figure | null; later: Figure; reason: string }[];
  noRevisions: string;
  notes: string[];
  rules: string[];
};
export type Figure = { value: string; url: string | null; detail: string };
export type MetricSeries = { metric: string; unit: string; points: YearPoint[]; breaks: { intro: string; reasons: string[] } };
export type YearPoint = ChartPoint & {
  label: string; period_end: string; basis_label: string;
  status_text: string; available: string; citations: string[]; notes: string[]; reported_as?: string;
};

export const derivedInputs: Record<string, string[]> = {
  working_capital: ["current_assets", "current_liabilities"], current_ratio: ["current_assets", "current_liabilities"],
};
