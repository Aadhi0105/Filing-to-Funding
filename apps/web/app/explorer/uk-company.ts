import "server-only";
import type { components } from "../api-types";
import { interestLabel, type UkReport } from "../international/uk/uk-replay";
import { dateLabel, statusLabel } from "../metric-format";
import type { CompanyModel } from "./company-model";

const kinds = { original: "Annual report", replacement: "Replacement report", withdrawal: "Withdrawn report" };
const statuses: Record<string, string> = { not_filed_by_cutoff: "Not received by this cutoff", withdrawn: "Report withdrawn" };
const yearOf = (end: string) => "FY" + end.slice(0, 4);

export function ukCompany(report: UkReport, ticker: string, history: components["schemas"]["UkHistory"]): CompanyModel {
  const issuer = report.issuers.find((entry) => entry.ticker === ticker)!;
  const end = report.period.period_end;
  return {
    market: "uk", name: issuer.name, ticker: "LSE " + ticker, version: report.dataset_version,
    accounting: "IFRS consolidated · GBP",
    cutoff: `Received by registry through ${dateLabel(report.filed_by)} (London)`,
    selected: { end, label: yearOf(end) },
    series: history.metrics.map(({ metric, unit, points }) => ({
      metric, unit,
      points: points.map((point) => ({
        fiscal_year: Number(point.period_end.slice(0, 4)), quarter: null, label: yearOf(point.period_end),
        period_start: point.period_start, period_end: point.period_end, value: point.value, status: point.status,
        reporting_basis: "consolidated", scope_key: point.scope_key ?? "consolidated", source_accessions: [],
        basis_label: "Consolidated, as first filed" + (point.basis_change ? "\nNew line: " + point.basis_change : ""),
        status_text: statuses[point.status] ?? statusLabel(point.status),
        available: point.eligible_on ? "Received " + dateLabel(point.eligible_on) : "—",
        citations: point.citations, notes: point.notes,
        reported_as: point.period_end === end ? issuer.facts[metric as keyof typeof issuer.facts]?.reported_label : undefined,
      })),
      breaks: {
        intro: "Years on either side of a gap are not directly comparable.",
        reasons: points.flatMap((point) => point.basis_change ? [`${yearOf(point.period_end)}: ${point.basis_change}`] : []),
      },
    })),
    filings: issuer.reports.map((filing) => ({
      key: filing.document_id, title: `${kinds[filing.report_type]}, received ${dateLabel(filing.registry_received_on)}`,
      url: filing.evidence_url, detail: filing.evidence_format === "zip" ? "Tagged report, ZIP download" : undefined,
    })),
    filingsMissing: "No annual report had reached the registry at this cutoff.",
    extra: issuer.reports.length ? [{ label: "Interest paid", value: interestLabel(issuer), detail: "In operating cash flow" }] : [],
    revisions: issuer.later_comparatives.map((item) => {
      const fact = issuer.facts[item.metric];
      return {
        metric: item.metric, unit: "GBP_millions", reason: item.reason,
        original: fact ? { value: fact.amount_gbp_millions, url: fact.citation, detail: `${yearOf(end)} report` } : null,
        later: { value: item.amount_gbp_millions, url: item.citation, detail: "Received " + dateLabel(item.eligible_on) },
      };
    }),
    noRevisions: `No later restatement of ${yearOf(end)} is recorded at this cutoff.`,
    notes: issuer.reports.flatMap((filing) => filing.notes),
    rules: [
      "Some UK companies deduct interest paid from operating cash flow and others report it under financing, so do not rank them by it.",
      "Companies House usually receives a report several weeks after the company publishes it.",
    ],
  };
}
