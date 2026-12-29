import "server-only";
import type { components } from "../api-types";
import { dateLabel, statusLabel } from "../metric-format";
import type { CompanyModel } from "./company-model";

const yearEnd = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
/** Japan's fiscal years are named by their end month, because the year number alone is ambiguous. */
const yearOf = (end: string) => yearEnd.format(new Date(end + "T00:00:00Z"));

export function japanCompany(report: components["schemas"]["JapanLiquidity"], ticker: string,
  history: components["schemas"]["JapanHistory"]): CompanyModel | null {
  const issuer = report.issuers.find((entry) => entry.ticker === ticker)!;
  const metrics = history.issuers.find((entry) => entry.ticker === ticker)?.metrics;
  if (!metrics) return null;
  const end = report.period.period_end;
  return {
    market: "jp", name: issuer.name, ticker: "TSE " + ticker, version: report.dataset_version,
    accounting: `${report.accounting_basis} consolidated · JPY`,
    cutoff: `Filed by ${dateLabel(report.filed_by)} (Tokyo)`,
    selected: { end, label: yearOf(end) },
    series: metrics.map(({ metric, unit, points }) => ({
      metric, unit,
      points: points.map((point) => {
        const reviewed = point.evidence_through ? `filings reviewed through ${dateLabel(point.evidence_through)}` : "not reviewed yet";
        return {
          fiscal_year: Number(point.period_end.slice(0, 4)), quarter: null, label: yearOf(point.period_end),
          period_start: point.period_start, period_end: point.period_end, value: point.value, status: point.status,
          // Years reviewed through different days are separate views, so the chart never joins them.
          reporting_basis: "consolidated", scope_key: reviewed, source_accessions: [],
          basis_label: "Consolidated, " + reviewed,
          status_text: statusLabel(point.status),
          available: point.evidence_through ? "Reviewed through " + dateLabel(point.evidence_through) : "—",
          citations: point.citations, notes: [],
        };
      }),
      breaks: {
        intro: "Each year’s filings were reviewed through a different day.",
        reasons: points.flatMap((point) => point.value !== null && !point.covers_cutoff
          ? [`${yearOf(point.period_end)}: reviewed only through ${dateLabel(point.evidence_through)}. Later amendments, if any, are not included.`] : []),
      },
    })),
    filings: issuer.filings.map((filing) => ({
      key: filing.document_id ?? filing.evidence_url,
      title: `${filing.document_type === "annual" ? "Annual securities report, filed" : "Amendment, filed"} ${dateLabel(filing.filed_on)}`,
      url: filing.evidence_url,
      detail: filing.amendment_scope === "executive_remuneration" ? "Executive remuneration. Liquidity figures unchanged." : undefined,
    })),
    filingsMissing: "The annual filing was unavailable at this cutoff.",
    extra: [], revisions: [], noRevisions: "Later restatements are not tracked for Japan. Figures are as filed for each year.",
    notes: issuer.scope_note ? [issuer.scope_note] : [],
    rules: ["Cash and cash equivalents may include restricted amounts."],
  };
}
