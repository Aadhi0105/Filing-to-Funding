import type { components } from "./api-types";
import { polishedLayoutEnabled } from "./feature-flags";

type Model = components["schemas"];
export type HistoryMetric = Model["MetricHistory"]["metric"];
export type ChartPoint = Omit<Model["Point"], "period_end"> & {
  period_end: string | null; fact_ids?: number[]; debt_basis?: string | null; label?: string;
  /** Plain wording shown instead of the scope key. */
  basis_label?: string;
};

export const metricGroups: [string, HistoryMetric[]][] = [
  ["Cash flow", ["free_cash_flow", "operating_cash_flow", "cash_capex", "fcf_margin", "cash_conversion"]],
  ["Liquidity", ["working_capital", "current_ratio", "cash_ratio"]],
  ["Borrowing", ["borrowing_debt", "net_borrowing_debt", "debt_to_assets", "cash_to_debt"]],
];
const historyMetrics = metricGroups.flatMap(([, metrics]) => metrics);
const metricLabels: Record<string, string> = {
  operating_cash_flow: "Operating cash flow", cash_capex: "Cash capital expenditure", free_cash_flow: "Free cash flow",
  fcf_margin: "FCF margin", cash_conversion: "Cash conversion", current_ratio: "Current ratio", cash_ratio: "Cash ratio",
  cash: "Cash and cash equivalents", current_assets: "Current assets", current_liabilities: "Current liabilities",
  working_capital: "Working capital", borrowing_debt: "Borrowing debt", net_borrowing_debt: "Net borrowing debt",
  cash_to_debt: "Cash to borrowing debt", debt_to_assets: "Borrowing debt to assets",
};
/** Filed inputs that use another name on screen. */
const filedConcepts: Record<string, string> = {
  cash_capex_outflow: "Cash capital expenditure", cash_and_equivalents: "Cash and cash equivalents",
};
export const scopeLabels: Record<string, string> = {
  historical_balance_sheet: "Reported balance sheet",
  itw_from_fifo_change: "Consolidated · FIFO basis",
  itw_before_fifo_change: "Consolidated · pre-FIFO basis",
  dov_2020_continuing_operations: "Continuing operations · FY2020",
  dov_including_esg: "Consolidated · including ESG",
  dov_excluding_esg: "Continuing operations · excluding ESG",
  rok_sensia_transition_year: "Consolidated · Sensia transition",
  rok_before_sensia_transition: "Consolidated · before Sensia transition",
};
export const basisLabels: Record<string, string> = {
  consolidated: "Consolidated",
  continuing_operations: "Continuing operations",
};
const debtBasisLabels: Record<string, string> = {
  finance_leases_deducted: "Finance leases deducted from debt",
  finance_leases_outside_debt: "Finance leases reported outside debt",
};
const statusLabels: Record<string, string> = {
  available: "Available",
  unsupported_by_snapshot: "Unavailable in this snapshot",
  conflicting_observations: "Conflicting filing evidence",
  missing_compatible_operands: "Missing compatible inputs",
  missing_compatible_quarters: "Incomplete trailing window",
  missing_compatible_denominator: "Missing compatible denominator",
  unverified_borrowing_basis: "Borrowing basis unverified",
  mixed_filings: "Inputs from different filings",
  nonpositive_denominator: "Nonpositive denominator",
  unsupported_issuer: "Borrowing debt not mapped for this company",
  unsupported_fiscal_period: "Fiscal period not supported",
  invalid_capex_basis: "Capital expenditure sign not accepted",
  invalid_borrowing_basis: "Borrowing inputs do not reconcile",
  period_not_ended: "Year not ended at this cutoff",
  not_filed_by_cutoff: "Not filed by this cutoff",
  no_reviewed_filing: "No reviewed filing",
};
const fmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const preciseFmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 });
const fmtDate = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });

export function dateLabel(value?: string | null) {
  return value ? fmtDate.format(new Date(`${value.slice(0, 10)}T12:00:00Z`)) : "—";
}

export function statusLabel(value: string) {
  return statusLabels[value] || value.replaceAll("_", " ");
}

export function labelFor(metric: string) {
  if (metricLabels[metric]) return metricLabels[metric];
  const words = metric.replaceAll("_", " ");
  if (!polishedLayoutEnabled) return words;
  return filedConcepts[metric] || words.charAt(0).toUpperCase() + words.slice(1);
}

export function displayValue(value: string | null, unit: string, compact = false, precise = false) {
  if (value === null) return "—";
  const amount = Number(value);
  if (unit === "JPY_millions") return `${amount < 0 ? "−" : ""}¥${BigInt(value.replace("-", "")).toLocaleString("en-US")}M`;
  if (unit === "GBP_millions") {
    const [whole, fractional] = value.split(".");
    const sign = whole.startsWith("-") ? "−" : "";
    const digits = BigInt(whole.replace("-", "")).toLocaleString("en-GB");
    return `${sign}£${digits}${fractional && (polishedLayoutEnabled || Number(fractional)) ? `.${fractional}` : ""}M`;
  }
  if (unit === "USD") {
    if (compact && Math.abs(amount) >= 1e6) {
      const divisor = Math.abs(amount) >= 1e9 ? 1e9 : 1e6;
      return `${amount < 0 ? "−" : ""}$${fmt.format(Math.abs(amount) / divisor)}${divisor === 1e9 ? "B" : "M"}`;
    }
    const [whole, fractional] = value.split(".");
    return `${whole.startsWith("-") ? "−" : ""}$${BigInt(whole.replace("-", "")).toLocaleString("en-US")}${fractional && Number(fractional) ? `.${fractional}` : ""}`;
  }
  const ratio = precise ? preciseFmt : fmt;
  if (unit === "fraction") return `${ratio.format(amount * 100)}%`;
  return `${ratio.format(amount)}×`;
}

export function periodKey(period: Pick<Model["Period"], "fiscal_year" | "quarter">) {
  return `${period.fiscal_year}-${period.quarter || 0}`;
}

export function fiscalLabel(year: number, quarter?: number | null) {
  return quarter ? `FY${year} Q${quarter}` : `FY${year}`;
}

export function historyMetric(value: string | null): HistoryMetric {
  return historyMetrics.find((metric) => metric === value) || "free_cash_flow";
}

/** Balances are measured at the period end, whatever the selected period type. */
export function isBalance(metric: string) {
  return metricGroups.some(([group, metrics]) => group !== "Cash flow" && metrics.some((item) => item === metric));
}

export function pointBasis(point: ChartPoint) {
  if (point.basis_label) return point.basis_label;
  const scope = scopeLabels[point.scope_key] || point.scope_key;
  return point.debt_basis ? `${scope} · ${debtBasisLabels[point.debt_basis] || point.debt_basis}` : scope;
}

/** Group reported points that share a basis. Withheld points never start a group. */
export function basisRuns(points: ChartPoint[]) {
  const runs: { key: string; points: ChartPoint[] }[] = [];
  for (const point of points) {
    if (point.value === null) continue;
    const key = [point.reporting_basis, point.scope_key, point.debt_basis || ""].join("|");
    if (runs.at(-1)?.key === key) runs.at(-1)!.points.push(point);
    else runs.push({ key, points: [point] });
  }
  return runs;
}

/** Fiscal periods absent from the response still take a place on the axis. */
export function chartSlots(points: ChartPoint[]) {
  const slots: { label: string; point?: ChartPoint }[] = [];
  points.forEach((point, index) => {
    const prior = points[index - 1];
    if (prior) {
      let { fiscal_year: year, quarter } = prior;
      for (;;) {
        if (quarter && quarter < 4) quarter += 1;
        else { year += 1; quarter = quarter ? 1 : null; }
        if (year > point.fiscal_year || (year === point.fiscal_year && (quarter || 0) >= (point.quarter || 0))) break;
        slots.push({ label: fiscalLabel(year, quarter) });
      }
    }
    slots.push({ label: point.label || fiscalLabel(point.fiscal_year, point.quarter), point });
  });
  return slots;
}
