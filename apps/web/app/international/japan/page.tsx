import { notFound } from "next/navigation";
import type { components } from "../../api-types";
import { Workspace } from "../../workspace";
import { japanDatasetsEnabled, japanPilotEnabled } from "../../feature-flags";
import { japanHistory, japanRead } from "./japan-api";
import { JapanDatasetControls } from "./japan-dataset-controls";
import { JapanHistoryPanel } from "./japan-history";
import { JapanLiquidityPanels, displayDate } from "./japan-liquidity";
import pilot from "./japan-v0001.json";
import styles from "./japan.module.css";

export const metadata = { title: "Japan Pilot | Filing-to-Funding" };

const route = "/international/japan";
const baselinePeriod = { period_start: pilot.periodStart, period_end: pilot.periodEnd, reviewed_through: pilot.coverageEnd };
const legacyMetrics = {
  cash: "cash", currentAssets: "current_assets", currentLiabilities: "current_liabilities",
  operatingCashFlow: "operating_cash_flow",
} as const;

type JapanReport = components["schemas"]["JapanLiquidity"];
type JapanPeriod = components["schemas"]["JapanPeriod"];
type Selection = { dataset_version?: string | string[]; period_end?: string | string[]; filed_by?: string | string[] };

const pageLink = (url: string, page: number) => url + "#page=" + page;

function validCutoff(value: string | string[], period: JapanPeriod): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      value < period.period_end || value > period.reviewed_through) return false;
  const day = new Date(value + "T00:00:00Z");
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
}

function bundledReport(cutoff: string): JapanReport {
  return {
    dataset_version: pilot.version, snapshot_id: "", period: baselinePeriod, filed_by: cutoff,
    cutoff_timezone: "Asia/Tokyo", currency: "JPY", amount_scale: 1_000_000,
    accounting_basis: "IFRS", scope: "consolidated",
    issuers: pilot.issuers.map(({ name, ticker, filing, facts, scopeNote }) => {
      const eligible = filing.filedOn <= cutoff;
      return {
        name, ticker, scope_note: eligible ? scopeNote : null,
        filings: eligible ? [{
          document_id: null, document_type: "annual", filed_on: filing.filedOn, eligible_on: filing.filedOn,
          evidence_url: pageLink(filing.url, filing.coverPage),
        }] : [],
        facts: eligible ? Object.fromEntries(Object.entries(facts).map(([key, fact]) => [
          legacyMetrics[key as keyof typeof legacyMetrics],
          { amount_jpy_millions: fact.amount, citation: pageLink(filing.url, fact.page) },
        ])) : {},
        working_capital: eligible ? facts.currentAssets.amount - facts.currentLiabilities.amount : null,
        current_ratio: eligible && facts.currentLiabilities.amount > 0
          ? (facts.currentAssets.amount / facts.currentLiabilities.amount).toFixed(2) : null,
      };
    }),
    benchmark: {
      observed_on: pilot.benchmark.observedOn, eligible_on: pilot.benchmark.availableOn,
      source_url: pilot.benchmark.sourceUrl, method_url: pilot.benchmark.methodUrl,
      yields_percent: pilot.benchmark.availableOn <= cutoff ? pilot.benchmark.yieldsPct : null,
    },
  };
}

export default async function JapanPilot({ searchParams }: { searchParams: Promise<Selection> }) {
  if (!japanPilotEnabled) notFound();
  const query = await searchParams;
  const catalog = japanDatasetsEnabled ? await japanRead("datasets") : null;
  const version = catalog?.versions.find((entry) => entry.version === (query.dataset_version ?? catalog.active_version));
  const period = version?.periods.find((entry) => entry.period_end === (query.period_end ?? version.periods[0].period_end));
  const shownVersion = version ?? catalog?.versions.find((entry) => entry.version === catalog.active_version);
  const shownPeriod = period ?? shownVersion?.periods[0] ?? baselinePeriod;
  const cutoff = query.filed_by === undefined ? shownPeriod.reviewed_through
    : validCutoff(query.filed_by, shownPeriod) ? query.filed_by : null;

  let alert: string | null = null;
  let report: JapanReport | null = null;
  let history: components["schemas"]["JapanHistory"] | null | undefined;
  if (japanDatasetsEnabled && !catalog) {
    alert = "The Japan dataset catalog is unavailable. Try again shortly.";
  } else if (japanDatasetsEnabled && !version) {
    alert = "Choose an available Japan dataset.";
  } else if (japanDatasetsEnabled && !period) {
    alert = "Choose a reporting year available in this Japan dataset.";
  } else if (cutoff === null) {
    alert = "Choose one valid cutoff between " + displayDate(shownPeriod.period_end) + " and " +
      displayDate(shownPeriod.reviewed_through) + ".";
  } else if (version && period) {
    const selection = { dataset_version: version.version, filed_by: cutoff, expected_snapshot_id: version.snapshot_id };
    const [candidate, points] = await Promise.all([
      japanRead("liquidity", new URLSearchParams({ ...selection, period_end: period.period_end })),
      japanHistory(new URLSearchParams(selection)),
    ]);
    history = points && (points.snapshot_id !== version.snapshot_id || points.filed_by !== cutoff) ? null : points;
    if (candidate?.snapshot_id === version.snapshot_id && candidate.dataset_version === version.version &&
        candidate.period.period_end === period.period_end && candidate.filed_by === cutoff) report = candidate;
    else alert = "The selected Japan data is unavailable. Reload to try again.";
  } else {
    report = bundledReport(cutoff);
  }

  return <Workspace route={route} snapshotLabel={"Japan pilot · " + (version?.version ?? (japanDatasetsEnabled ? "datasets" : pilot.version))}>
    <header className="page-heading">
      <div>
        <h1>Japan liquidity pilot</h1>
        <p>Compare Hitachi and Mitsubishi Heavy Industries using their annual securities reports.</p>
      </div>
    </header>

    <section className="panel controls" aria-label="Japan filing replay">
      {catalog && shownVersion && <JapanDatasetControls
        route={route} catalog={catalog} selected={shownVersion} periodEnd={shownPeriod.period_end} />}
      {(!japanDatasetsEnabled || shownVersion) && <form action={route} className={catalog ? styles.cutoffForm : undefined}>
        <div className="controls-row">
          {shownVersion && <>
            <input type="hidden" name="dataset_version" value={shownVersion.version} />
            <input type="hidden" name="period_end" value={shownPeriod.period_end} />
          </>}
          <div className="field">
            <label htmlFor="japan-cutoff">Filed by (Tokyo)</label>
            <input key={shownPeriod.period_end + (cutoff ?? "")} id="japan-cutoff" name="filed_by" type="date"
              min={shownPeriod.period_end} max={shownPeriod.reviewed_through}
              defaultValue={cutoff ?? ""} required aria-describedby="japan-coverage" />
          </div>
          <button type="submit" className="button button-primary">Apply cutoff</button>
        </div>
        <p className={styles.coverage} id="japan-coverage">
          Reviewed period ends {displayDate(shownPeriod.period_end)}. Replay through {displayDate(shownPeriod.reviewed_through)},
          using the end of each Tokyo calendar day.
        </p>
      </form>}
      {catalog && !report && <a className={styles.reset} href={route}>Open the active Japan dataset</a>}
    </section>

    {alert && <p className="panel notice error" role="alert">{alert}</p>}
    {report && <JapanLiquidityPanels report={report} />}
    {report && history && <JapanHistoryPanel key={history.snapshot_id + history.filed_by} history={history} />}
    {report && history === null && <p className="panel notice error" role="alert">
      The annual history is unavailable. Reload to try again.</p>}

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
