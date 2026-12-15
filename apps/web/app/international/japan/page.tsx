import { notFound } from "next/navigation";
import { Workspace } from "../../workspace";
import { japanPilotEnabled } from "../../feature-flags";
import pilot from "./japan-v0001.json";
import styles from "./japan.module.css";

export const metadata = { title: "Japan Pilot | Filing-to-Funding" };

const route = "/international/japan";
const yenMillions = new Intl.NumberFormat("en-US");
const ratio = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dateLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });

const reportedMetrics = [
  ["cash", "Cash and cash equivalents"],
  ["currentAssets", "Current assets"],
  ["currentLiabilities", "Current liabilities"],
  ["operatingCashFlow", "Operating cash flow"],
] as const;

const displayDate = (day: string) => dateLabel.format(new Date(day + "T00:00:00Z"));
const pageLink = (url: string, page: number) => url + "#page=" + page;

function validCutoff(value: string | string[] | undefined): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      value < pilot.periodEnd || value > pilot.coverageEnd) return false;
  const day = new Date(value + "T00:00:00Z");
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
}

export default async function JapanPilot({
  searchParams,
}: {
  searchParams: Promise<{ filed_by?: string | string[] }>;
}) {
  if (!japanPilotEnabled) notFound();
  const { filed_by: requested } = await searchParams;
  const cutoff = requested === undefined ? pilot.coverageEnd : validCutoff(requested) ? requested : null;
  const visibleIssuers = pilot.issuers.filter(({ filing }) => cutoff !== null && filing.filedOn <= cutoff);
  const showBenchmark = cutoff !== null && pilot.benchmark.availableOn <= cutoff;

  return <Workspace route={route} snapshotLabel={"Japan pilot · " + pilot.version}>
    <header className="page-heading">
      <div>
        <h1>Japan liquidity pilot</h1>
        <p>Compare Hitachi and Mitsubishi Heavy Industries using their annual securities reports.</p>
      </div>
    </header>

    <section className="panel controls" aria-label="Japan filing replay">
      <form action={route}>
        <div className="controls-row">
          <div className="field">
            <label htmlFor="japan-cutoff">Filed by (Tokyo)</label>
            <input id="japan-cutoff" name="filed_by" type="date" min={pilot.periodEnd} max={pilot.coverageEnd}
              defaultValue={cutoff ?? ""} required aria-describedby="japan-coverage" />
          </div>
          <button type="submit" className="button button-primary">Apply cutoff</button>
        </div>
      </form>
      <p className={styles.coverage} id="japan-coverage">
        Reviewed period ends {displayDate(pilot.periodEnd)}. Replay through {displayDate(pilot.coverageEnd)},
        using the end of each Tokyo calendar day.
      </p>
    </section>

    {cutoff === null ? <p className="panel notice error" role="alert">
      Choose one valid cutoff between {displayDate(pilot.periodEnd)} and {displayDate(pilot.coverageEnd)}.
    </p> : <>
      <section className="panel research-section" aria-labelledby="japan-metrics">
        <div className="panel-heading"><div>
          <h2 id="japan-metrics">Reported liquidity</h2>
          <p>{pilot.accountingBasis} consolidated · JPY millions · Year ended {displayDate(pilot.periodEnd)}</p>
        </div></div>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Japan liquidity comparison table">
          <table className={styles.metrics}>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                {pilot.issuers.map((issuer) => <th scope="col" key={issuer.ticker}>
                  {issuer.name}<small>TSE {issuer.ticker}</small>
                </th>)}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Annual filing</th>
                {pilot.issuers.map(({ ticker, filing }) => <td key={ticker}>
                  {filing.filedOn <= cutoff
                    ? <a href={pageLink(filing.url, filing.coverPage)}>Filed {displayDate(filing.filedOn)}</a>
                    : "Unavailable at this cutoff"}
                </td>)}
              </tr>
              {reportedMetrics.map(([key, label]) => <tr key={key}>
                <th scope="row">{label}</th>
                {pilot.issuers.map(({ ticker, name, filing, facts }) => <td key={ticker}>
                  {filing.filedOn <= cutoff ? <a href={pageLink(filing.url, facts[key].page)}
                    aria-label={name + " " + label + " evidence, " + yenMillions.format(facts[key].amount) + " JPY million"}>
                    {yenMillions.format(facts[key].amount)}
                  </a> : "—"}
                </td>)}
              </tr>)}
              <tr>
                <th scope="row">Working capital<small>Current assets less current liabilities</small></th>
                {pilot.issuers.map(({ ticker, filing, facts }) => <td key={ticker}>
                  {filing.filedOn <= cutoff ? yenMillions.format(facts.currentAssets.amount - facts.currentLiabilities.amount) : "—"}
                </td>)}
              </tr>
              <tr>
                <th scope="row">Current ratio<small>Current assets divided by current liabilities</small></th>
                {pilot.issuers.map(({ ticker, filing, facts }) => <td key={ticker}>
                  {filing.filedOn <= cutoff && facts.currentLiabilities.amount > 0
                    ? ratio.format(facts.currentAssets.amount / facts.currentLiabilities.amount) + "×" : "—"}
                </td>)}
              </tr>
            </tbody>
          </table>
        </div>
        {visibleIssuers.length === 0 && <p className={styles.notes}>Neither annual report was eligible at this cutoff.</p>}
        {visibleIssuers.map(({ ticker, name, scopeNote, filing, facts }) => scopeNote &&
          <p className={styles.notes} key={ticker}><strong>{name}</strong> {scopeNote}{" "}
            <a href={pageLink(filing.url, facts.operatingCashFlow.page)}>Cash-flow statement</a></p>)}
      </section>

      <section className="panel research-section" aria-labelledby="japan-jgb">
        <div className="panel-heading"><div>
          <h2 id="japan-jgb">{pilot.benchmark.name}</h2>
          <p>Fiscal year-end reference · {displayDate(pilot.benchmark.observedOn)}</p>
        </div></div>
        <div className={styles.benchmark}>
          {showBenchmark ? <dl className="rate-grid">
            {Object.entries(pilot.benchmark.yieldsPct).map(([maturity, value]) =>
              <div key={maturity}><dt>{maturity}</dt><dd>{value}%</dd></div>)}
          </dl> : <p className={styles.unavailable}>The year-end yields were unavailable at this cutoff.</p>}
          <p>Source: <a href={pilot.benchmark.sourceUrl}>{pilot.benchmark.market}</a>. Filing-to-Funding selected and formatted these tenors.
            Available from {displayDate(pilot.benchmark.availableOn)} Tokyo time under the ministry’s{" "}
            <a href={pilot.benchmark.methodUrl}>next-business-day publication schedule</a>.</p>
        </div>
      </section>
    </>}

    <section className="panel research-section" aria-labelledby="japan-comparability">
      <div className="panel-heading"><div>
        <h2 id="japan-comparability">Comparison rules</h2>
        <p>Amounts and ratios use the consolidated figures as filed. Cash and equivalents may include restrictions.</p>
      </div></div>
      <ul className={styles.rules}>
        <li>For a cross-market amount comparison, align the reporting period and accounting scope, then use a cited period-end FX rate for balances or a matching period rate for flows.</li>
        <li>Compare ratios only when the inputs have equivalent definitions, accounting classifications and treatment of disposals. This pilot omits combined peer rankings and FX conversion.</li>
        <li>JGB yields are yen sovereign benchmarks. Corporate rates also depend on the borrower, instrument, maturity and credit spread.</li>
      </ul>
    </section>
  </Workspace>;
}
