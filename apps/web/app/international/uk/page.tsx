import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { sharedFilingsEnabled, ukMarketEnabled } from "../../feature-flags";
import { oldPageLink, overviewLink } from "../../overview/markets";
import { Workspace } from "../../workspace";
import { displayDate, issuerEvidenceId } from "../japan/japan-liquidity";
import styles from "../japan/japan.module.css";
import { UkHistoryPanel } from "./uk-history";
import { interestLabel, poundMillions, resolveUkHistory, resolveUkReplay, ukReportFilters, UkReplayControls, type UkSelection } from "./uk-replay";

export const metadata = { title: "UK Filing Evidence | Filing-to-Funding" };

const route = "/international/uk";
const metrics = [
  ["cash", "Cash and cash equivalents"],
  ["current_assets", "Current assets"],
  ["current_liabilities", "Current liabilities"],
  ["operating_cash_flow", "Operating cash flow"],
] as const;

export default async function UkEvidence({ searchParams }: { searchParams: Promise<UkSelection> }) {
  if (!ukMarketEnabled) notFound();
  const query = await searchParams;
  if (sharedFilingsEnabled) redirect(oldPageLink("uk", query));
  const replay = await resolveUkReplay(query);
  const { report, alert } = replay;
  const overview = overviewLink("uk", report ? ukReportFilters(report) : undefined);
  const selected = report?.issuers.find((issuer) => issuer.ticker === query.company);
  const history = report && selected ? await resolveUkHistory(report, selected.ticker) : null;
  const noted = report?.issuers.filter((issuer) =>
    issuer.later_comparatives.length > 0 || issuer.reports.some((entry) => entry.notes.length > 0)) ?? [];

  return <Workspace route={route} overviewQuery={overview.slice("/overview".length)}
    snapshotLabel={report ? "UK dataset · " + report.dataset_version : "UK datasets"}>
    <header className="page-heading"><div>
      <h1>UK filing evidence</h1>
      <p>Trace each figure to the annual report filed at Companies House.</p>
    </div></header>
    <Link className="view-link" href={overview}>Back to UK Overview</Link>
    <UkReplayControls replay={replay} route={route} company={selected?.ticker} />
    {alert && <p className="panel notice error" role="alert">{alert}</p>}
    {history && <UkHistoryPanel history={history} />}
    {selected && !history && <p className="panel notice error" role="alert">UK company history is unavailable.</p>}
    {report && <section className="panel research-section" aria-labelledby="uk-metrics">
      <div className="panel-heading"><div>
        <h2 id="uk-metrics">Reported liquidity</h2>
        <p>IFRS consolidated · GBP millions · Year ended {displayDate(report.period.period_end)}</p>
      </div></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="UK liquidity comparison table">
        <table className={styles.metrics}>
          <thead><tr>
            <th scope="col">Company</th>
            <th scope="col">Registry receipt date</th>
            {metrics.map(([key, label]) => <th scope="col" key={key}>{label}</th>)}
            <th scope="col">Interest paid<small>In operating cash flow</small></th>
            <th scope="col">Working capital<small>Current assets less current liabilities</small></th>
            <th scope="col">Current ratio<small>Current assets divided by current liabilities</small></th>
          </tr></thead>
          <tbody>
            {report.issuers.map((issuer) => <tr key={issuer.lei} id={issuerEvidenceId(issuer.ticker)} tabIndex={-1}>
              <th scope="row">{issuer.name}<small>LSE {issuer.ticker}</small>
                <Link href={route + "?" + new URLSearchParams({ ...Object.fromEntries(ukReportFilters(report)),
                  company: issuer.ticker }) + "#uk-company-history"}>View {issuer.ticker} annual history</Link>
              </th>
              <td>{issuer.reports.length ? issuer.reports.map((filing) => <div key={filing.document_id}>
                <a href={filing.evidence_url}>
                  {filing.report_type === "original" ? "" : filing.report_type === "replacement" ? "Replaced " : "Withdrawn "}
                  {displayDate(filing.registry_received_on)}
                </a>
                {filing.evidence_format === "zip" && <small>Tagged report, ZIP download</small>}
              </div>) : "Unavailable at this cutoff"}</td>
              {metrics.map(([key, label]) => {
                const fact = issuer.facts[key];
                const value = poundMillions(fact?.amount_gbp_millions);
                return <td key={key}>{fact ? <a href={fact.citation} title={"Reported as “" + fact.reported_label + "”"}
                  aria-label={issuer.name + " " + label + " evidence, " + value + " GBP million"}>{value}</a> : "—"}</td>;
              })}
              <td>{interestLabel(issuer)}</td>
              <td>{poundMillions(issuer.working_capital)}</td>
              <td>{issuer.current_ratio === null ? "—" : issuer.current_ratio + "×"}</td>
            </tr>)}
          </tbody>
        </table>
      </div>
      {report.issuers.every((issuer) => issuer.reports.length === 0) &&
        <p className={styles.notes}>No annual reports had reached the registry at this cutoff.</p>}
      {noted.map((issuer) => <p className={styles.notes} key={issuer.lei}>
        <strong>{issuer.name}</strong> {issuer.reports.flatMap((filing) => filing.notes).join(" ")}
        {issuer.later_comparatives.map((item) => <span key={item.metric + item.eligible_on}>
          {" "}A later report, received {displayDate(item.eligible_on)}, shows{" "}
          <a href={item.citation}>{poundMillions(item.amount_gbp_millions)}</a> for this year’s{" "}
          {metrics.find(([key]) => key === item.metric)?.[1].toLowerCase()}. {item.reason} The original figure stays in the table.
        </span>)}
      </p>)}
    </section>}

    <section className="panel research-section" aria-labelledby="uk-comparability">
      <div className="panel-heading"><div>
        <h2 id="uk-comparability">Comparison rules</h2>
        <p>Figures are consolidated amounts as first reported. Labels differ between companies.</p>
      </div></div>
      <ul className={styles.rules}>
        <li>Do not rank operating cash flow across these companies. Some deduct interest paid and others report it under financing.</li>
        <li>Registry receipt dates come from Companies House and follow a company’s own publication, often by several weeks.</li>
        <li>These companies were selected for their UK listing and available reports. They are not a sample of the market.</li>
        <li>This view has no sterling interest-rate benchmark and converts no currencies.</li>
      </ul>
    </section>
  </Workspace>;
}
