import type { ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, ExternalLink } from "lucide-react";
import type { components } from "../api-types";
import { ukMarketEnabled } from "../feature-flags";
import { japanRead } from "../international/japan/japan-api";
import { ukRead } from "../international/uk/uk-replay";
import { dateLabel } from "../metric-format";
import { companyLink, explorerLink, filingsLink, overviewLink } from "../overview/markets";
import { MarketSwitch } from "../overview/market-switch";
import { Workspace } from "../workspace";
import { japanFilings, ukFilings, type FilingList } from "./filing-list";

type Query = Record<string, string | string[] | undefined>;
type Catalog = components["schemas"]["JapanCatalog"] | components["schemas"]["UkCatalog"];

const markets = {
  jp: {
    name: "Japan", exchange: "TSE", dateColumn: "Public record day (Tokyo)",
    dateRule: "Dates are EDINET public record days in Tokyo. A report counts from the end of that day.",
    later: "Later restatements are not tracked for Japan. Figures are as filed for each year.",
    catalog: () => japanRead("datasets"), filings: japanFilings,
  },
  uk: {
    name: "UK", exchange: "LSE", dateColumn: "Received (London)",
    dateRule: "Dates are the days Companies House received each report. A report counts from the end of that London day. Companies usually publish earlier.",
    later: "Later figures come from a following year’s report. The original figures stay in use across the site.",
    catalog: () => ukRead<components["schemas"]["UkCatalog"]>("datasets"), filings: ukFilings,
  },
};

const Problem = ({ children }: { children: ReactNode }) => <p className="panel notice error" role="alert">{children}</p>;

function reviewedThrough({ reviewed }: FilingList) {
  const days = new Set(reviewed.map(({ through }) => through));
  if (days.size === 1) return `Reviewed through ${dateLabel(reviewed[0].through)}.`;
  return "Reviewed through " + reviewed.map(({ periodEnd, through }) =>
    `${dateLabel(through)} for years ended ${dateLabel(periodEnd)}`).join(", and ") + ".";
}

export async function MarketFilings({ query }: { query: Query }) {
  const { market } = query;
  if (market !== "jp" && !(market === "uk" && ukMarketEnabled)) {
    return <Workspace route="/data-quality" snapshotLabel="Company datasets">
      <header className="page-heading"><div><h1>Data Quality & Filing History</h1></div></header>
      <MarketSwitch uk={ukMarketEnabled} page="/data-quality" />
      <Problem>This filing market is not available. Choose a market above.</Problem>
    </Workspace>;
  }
  const source = markets[market];
  const catalog: Catalog | null = await source.catalog();
  const version = catalog?.versions.find((entry) => entry.version === (query.dataset_version ?? catalog.active_version));
  const list = version ? await source.filings(version) : null;
  const companies = [...new Map(list?.rows.map(({ ticker, company }) => [ticker, company]))]
    .sort(([, left], [, right]) => left.localeCompare(right));
  // The form sends an empty company for "All companies".
  const company = query.company || undefined;
  const known = company === undefined || companies.some(([ticker]) => ticker === company);
  const rows = known ? list?.rows.filter(({ ticker }) => company === undefined || ticker === company)
    .sort((left, right) => left.company.localeCompare(right.company) || right.periodEnd.localeCompare(left.periodEnd) ||
      left.availableOn.localeCompare(right.availableOn)) : undefined;
  const later = rows?.some((row) => row.later.length);
  const filters = new URLSearchParams(version && { dataset_version: version.version });
  if (company !== undefined && known) filters.set("company", String(company));

  return <Workspace route="/data-quality" snapshotLabel={version ? "Dataset " + version.version : source.name + " datasets"}
    overviewQuery={overviewLink(market, filters).slice("/overview".length)} explorerQuery={explorerLink(market, filters).slice(1)}
    filingsQuery={filingsLink(market, filters).slice("/data-quality".length)}>
    <header className="page-heading"><div><h1>Data Quality & Filing History</h1>
      <p>Trace each {source.name} report to its public source.</p></div></header>
    <MarketSwitch market={market} uk={ukMarketEnabled} page="/data-quality" />
    {catalog && <form className="panel controls" action="/data-quality" aria-label="Filing history filters">
      <input type="hidden" name="market" value={market} />
      <div className="controls-row" key={filters.toString()}>
        {companies.length > 0 && <div className="field"><label htmlFor="filing-company">Company</label>
          <div className="select-wrap"><select id="filing-company" name="company" defaultValue={known ? company ?? "" : ""}>
            <option value="">All companies</option>
            {companies.map(([ticker, name]) => <option key={ticker} value={ticker}>{ticker} — {name}</option>)}
          </select><ChevronDown size={16} /></div></div>}
        <div className="field"><label htmlFor="filing-dataset">Dataset</label>
          <div className="select-wrap"><select id="filing-dataset" name="dataset_version" defaultValue={version?.version ?? catalog.active_version}>
            {catalog.versions.slice().reverse().map((entry) => <option key={entry.version} value={entry.version}>
              {entry.version}{entry.status === "active" ? " (active)" : ""}</option>)}
          </select><ChevronDown size={16} /></div></div>
        <button type="submit" className="button button-primary">Show filings</button>
      </div>
      <p className="explorer-coverage">{list && reviewedThrough(list)} {source.dateRule} This market is reviewed about every three
        months, not daily, so newer reports may be missing.</p>
    </form>}
    {!catalog && <Problem>The {source.name} dataset catalog is unavailable. Try again shortly.</Problem>}
    {catalog && !version && <Problem>Choose an available {source.name} dataset.</Problem>}
    {version && !list && <Problem>The {source.name} filing history is unavailable. Reload to try again.</Problem>}
    {list && !known && <Problem>This company is not in the selected {source.name} dataset. Choose a company from the list.</Problem>}

    {rows && <section className="panel research-section" aria-labelledby="market-filings">
      <div className="panel-heading"><div><h2 id="market-filings">{source.name} filing history</h2>
        <p>{rows.length} {rows.length === 1 ? "report" : "reports"} · {version!.version}</p></div></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Filing history table"><table className="filing-list">
        <thead><tr><th scope="col">Company</th><th scope="col">Report</th><th scope="col">Fiscal year ended</th>
          <th scope="col">{source.dateColumn}</th><th scope="col">Source</th>{later && <th scope="col">Later figures</th>}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.key} data-testid="filing-row" data-period={row.periodEnd} data-available={row.availableOn}>
          <th scope="row"><Link className="text-button" prefetch={false} aria-label={`Explore ${row.ticker}, year ended ${dateLabel(row.periodEnd)}`}
            href={companyLink(market, row.ticker, new URLSearchParams({ dataset_version: version!.version, period_end: row.periodEnd })).href}>
            {row.company}</Link><small>{source.exchange} {row.ticker}</small></th>
          <td>{row.type}{row.detail && <small>{row.detail}</small>}</td>
          <td>{dateLabel(row.periodEnd)}</td><td>{dateLabel(row.availableOn)}</td>
          <td><a href={row.url} target="_blank" rel="noreferrer">View report <ExternalLink size={13} /></a></td>
          {later && <td className="later-figures">{row.later.length ? row.later.map((item) => <div key={item.url + item.label}>
            <a href={item.url} target="_blank" rel="noreferrer">{item.label}</a></div>) : "—"}</td>}
        </tr>)}</tbody></table></div>
      <p className="filing-notes">{source.later}</p>
    </section>}
  </Workspace>;
}
