import type { components } from "../../api-types";
import styles from "./japan.module.css";

type Report = components["schemas"]["JapanLiquidity"];
type Issuer = components["schemas"]["JapanIssuer"];
const yenMillions = new Intl.NumberFormat("en-US");
const dateLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
export const issuerEvidenceId = (ticker: string) => "issuer-" + ticker;
export const displayDate = (day: string) => dateLabel.format(new Date(day + "T00:00:00Z"));

const reportedMetrics = [
  ["cash", "Cash and cash equivalents"],
  ["current_assets", "Current assets"],
  ["current_liabilities", "Current liabilities"],
  ["operating_cash_flow", "Operating cash flow"],
] as const;

function filingKey(filing: Issuer["filings"][number]) {
  return filing.document_id ?? filing.evidence_url;
}

export function JapanLiquidityPanels({ report }: { report: Report }) {
  const { issuers, benchmark, period } = report;
  const amendments = issuers.some((issuer) => issuer.filings.some((filing) => filing.document_type === "amendment"));
  return <>
    <section className="panel research-section" aria-labelledby="japan-metrics">
      <div className="panel-heading"><div>
        <h2 id="japan-metrics">Reported liquidity</h2>
        <p>{report.accounting_basis} consolidated · JPY millions · Year ended {displayDate(period.period_end)}</p>
      </div></div>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Japan liquidity comparison table">
        <table className={styles.metrics}>
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {issuers.map((issuer) => <th scope="col" key={issuer.ticker}>
                {issuer.name}<small>TSE {issuer.ticker}</small>
              </th>)}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Annual filing</th>
              {issuers.map(({ ticker, filings }) => {
                const original = filings.find((filing) => filing.document_type === "annual");
                return <td key={ticker} id={issuerEvidenceId(ticker)} tabIndex={-1}>{original
                  ? <a href={original.evidence_url}>Filed {displayDate(original.filed_on)}</a>
                  : "Unavailable at this cutoff"}</td>;
              })}
            </tr>
            {amendments && <tr>
              <th scope="row">Filing amendments</th>
              {issuers.map(({ ticker, filings }) => {
                const eligible = filings.filter((filing) => filing.document_type === "amendment");
                return <td key={ticker}>{eligible.length ? eligible.map((filing) =>
                  <div key={filingKey(filing)}>
                    <a href={filing.evidence_url}>Amended {displayDate(filing.filed_on)}</a>
                    {filing.amendment_scope === "executive_remuneration" &&
                      <small>Executive remuneration. Liquidity figures unchanged.</small>}
                  </div>) : "—"}</td>;
              })}
            </tr>}
            {reportedMetrics.map(([key, label]) => <tr key={key}>
              <th scope="row">{label}</th>
              {issuers.map(({ ticker, name, facts }) => {
                const fact = facts[key];
                const value = fact && yenMillions.format(fact.amount_jpy_millions);
                return <td key={ticker}>{fact ? <a href={fact.citation}
                  aria-label={name + " " + label + " evidence, " + value + " JPY million"}>{value}</a> : "—"}</td>;
              })}
            </tr>)}
            <tr>
              <th scope="row">Working capital<small>Current assets less current liabilities</small></th>
              {issuers.map(({ ticker, working_capital }) => <td key={ticker}>
                {working_capital === null ? "—" : yenMillions.format(working_capital)}
              </td>)}
            </tr>
            <tr>
              <th scope="row">Current ratio<small>Current assets divided by current liabilities</small></th>
              {issuers.map(({ ticker, current_ratio }) => <td key={ticker}>
                {current_ratio === null ? "—" : current_ratio + "×"}
              </td>)}
            </tr>
          </tbody>
        </table>
      </div>
      {issuers.every((issuer) => issuer.filings.length === 0) &&
        <p className={styles.notes}>No annual reports were eligible at this cutoff.</p>}
      {issuers.map(({ ticker, name, scope_note, facts }) => scope_note &&
        <p className={styles.notes} key={ticker}><strong>{name}</strong> {scope_note}
          {facts.operating_cash_flow && <> <a href={facts.operating_cash_flow.citation}>Cash-flow statement</a></>}
        </p>)}
    </section>

    <JapanBenchmarkPanel benchmark={benchmark} />
  </>;
}

export function JapanBenchmarkPanel({ benchmark }: { benchmark: Report["benchmark"] }) {
  return <section className="panel research-section" aria-labelledby="japan-jgb">
    <div className="panel-heading"><div>
      <h2 id="japan-jgb">Japanese government bond yields</h2>
      <p>Fiscal year-end reference · {displayDate(benchmark.observed_on)}</p>
    </div></div>
    <div className={styles.benchmark}>
      {benchmark.yields_percent ? <dl className="rate-grid">
        {(["2Y", "5Y", "10Y"] as const).map((maturity) =>
          <div key={maturity}><dt>{maturity}</dt><dd>{benchmark.yields_percent?.[maturity]}%</dd></div>)}
      </dl> : <p className={styles.unavailable}>The year-end yields were unavailable at this cutoff.</p>}
      <p>Source: <a href={benchmark.source_url}>Japan Ministry of Finance</a>. Filing-to-Funding selected and formatted these tenors.
        Available from {displayDate(benchmark.eligible_on)} Tokyo time under the ministry’s{" "}
        <a href={benchmark.method_url}>next-business-day publication schedule</a>.</p>
    </div>
  </section>;
}
