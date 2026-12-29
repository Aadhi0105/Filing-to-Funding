import "server-only";
import type { components } from "../api-types";
import { japanRead } from "../international/japan/japan-api";
import { ukRead } from "../international/uk/uk-replay";
import { dateLabel, displayValue, labelFor } from "../metric-format";

type Model = components["schemas"];
export type FilingRow = {
  key: string; ticker: string; company: string; type: string; periodEnd: string; availableOn: string;
  url: string; detail?: string; later: { label: string; url: string }[];
};
export type FilingList = {
  rows: FilingRow[];
  reviewed: { periodEnd: string; through: string }[];
};
type Version = Model["JapanVersion"] | Model["UkVersion"];

/** Reads every reporting year of one dataset. A missing year fails the whole list, so a gap is never shown as complete. */
async function readYears<Report extends { snapshot_id: string; period: { period_end: string } }>(
  version: Version, read: (parameters: URLSearchParams) => Promise<Report | null>,
) {
  const reports = await Promise.all(version.periods.map(({ period_end, reviewed_through }) => read(new URLSearchParams({
    dataset_version: version.version, period_end, filed_by: reviewed_through, expected_snapshot_id: version.snapshot_id,
  }))));
  return reports.every((report, index): report is Awaited<Report> => report?.snapshot_id === version.snapshot_id &&
    report.period.period_end === version.periods[index].period_end) ? reports : null;
}
const reviewed = (version: Version) =>
  version.periods.map(({ period_end, reviewed_through }) => ({ periodEnd: period_end, through: reviewed_through }));

export async function japanFilings(version: Version): Promise<FilingList | null> {
  const reports = await readYears(version, (parameters) => japanRead("liquidity", parameters));
  return reports && {
    reviewed: reviewed(version),
    rows: reports.flatMap((report) => report.issuers.flatMap((issuer) => issuer.filings.map((filing) => ({
      key: filing.evidence_url, ticker: issuer.ticker, company: issuer.name,
      type: filing.document_type === "annual" ? "Annual securities report" : "Amendment",
      periodEnd: report.period.period_end, availableOn: filing.eligible_on, url: filing.evidence_url,
      detail: filing.amendment_scope === "executive_remuneration" ? "Executive remuneration. Liquidity figures unchanged." : undefined,
      later: [],
    })))),
  };
}

const ukTypes = { original: "Annual report", replacement: "Replacement report", withdrawal: "Withdrawn report" };

export async function ukFilings(version: Version): Promise<FilingList | null> {
  const reports = await readYears(version, (parameters) => ukRead<Model["UkLiquidity"]>("liquidity", parameters));
  return reports && {
    reviewed: reviewed(version),
    rows: reports.flatMap((report) => report.issuers.flatMap((issuer) => issuer.reports.map((filing, index) => ({
      key: filing.document_id, ticker: issuer.ticker, company: issuer.name, type: ukTypes[filing.report_type],
      periodEnd: report.period.period_end, availableOn: filing.registry_received_on, url: filing.evidence_url,
      detail: filing.evidence_format === "zip" ? "Tagged report, ZIP download" : undefined,
      // Later figures belong to the year, so they sit beside its first report only.
      later: index ? [] : issuer.later_comparatives.map((item) => ({
        label: `${labelFor(item.metric)} ${displayValue(item.amount_gbp_millions, "GBP_millions")}, received ${dateLabel(item.eligible_on)}`,
        url: item.citation,
      })),
    })))),
  };
}
