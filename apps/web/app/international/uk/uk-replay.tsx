import "server-only";
import type { components } from "../../api-types";
import { overviewLink } from "../../overview/markets";
import { JapanDatasetControls } from "../japan/japan-dataset-controls";
import { displayDate } from "../japan/japan-liquidity";
import { validCutoff, type JapanSelection } from "../japan/japan-replay";
import styles from "../japan/japan.module.css";
import { marketFetch } from "../market-api";

type Catalog = components["schemas"]["UkCatalog"];
export type UkReport = components["schemas"]["UkLiquidity"];
export type UkIssuer = components["schemas"]["UkIssuer"];
export type UkSelection = JapanSelection;

const amountLabel = new Intl.NumberFormat("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
export const poundMillions = (amount: string | null | undefined) => amount ? amountLabel.format(Number(amount)) : "—";
export const interestLabel = (issuer: UkIssuer) => {
  const treatment = issuer.reports.findLast((report) => report.interest_paid_in)?.interest_paid_in;
  return treatment === "operating" ? "Deducted" : treatment === "financing" ? "Not deducted" : "—";
};

export function ukReportFilters(report: UkReport) {
  return new URLSearchParams({
    dataset_version: report.dataset_version, period_end: report.period.period_end, filed_by: report.filed_by,
  });
}

async function ukRead<Result>(path: "datasets" | "liquidity", parameters?: URLSearchParams) {
  const response = await marketFetch("uk", path, parameters);
  return response?.ok ? await response.json().catch(() => null) as Result | null : null;
}

export async function resolveUkReplay(query: UkSelection) {
  const catalog = await ukRead<Catalog>("datasets");
  const active = catalog?.versions.find((entry) => entry.version === catalog.active_version);
  const version = query.dataset_version === undefined ? active
    : catalog?.versions.find((entry) => entry.version === query.dataset_version);
  const period = query.period_end === undefined ? version?.periods[0]
    : version?.periods.find((entry) => entry.period_end === query.period_end);
  const shownVersion = version ?? active;
  const shownPeriod = period ?? shownVersion?.periods[0];
  const cutoff = !shownPeriod ? null : query.filed_by === undefined ? shownPeriod.reviewed_through
    : validCutoff(query.filed_by, shownPeriod) ? query.filed_by : null;

  let alert: string | null = null;
  let report: UkReport | null = null;
  if (!catalog || !shownPeriod) alert = "The UK dataset catalog is unavailable. Try again shortly.";
  else if (!version) alert = "Choose an available UK dataset.";
  else if (!period) alert = "Choose a reporting year available in this UK dataset.";
  else if (cutoff === null) {
    alert = "Choose one valid cutoff between " + displayDate(shownPeriod.period_end) + " and " +
      displayDate(shownPeriod.reviewed_through) + ".";
  } else {
    const candidate = await ukRead<UkReport>("liquidity", new URLSearchParams({
      dataset_version: version.version, period_end: period.period_end, filed_by: cutoff,
      expected_snapshot_id: version.snapshot_id,
    }));
    if (candidate?.snapshot_id === version.snapshot_id && candidate.dataset_version === version.version &&
        candidate.period.period_end === period.period_end && candidate.filed_by === cutoff) report = candidate;
    else alert = "The selected UK data is unavailable. Reload to try again.";
  }
  return { catalog, shownVersion, shownPeriod, cutoff, alert, report };
}

export function UkReplayControls({ replay, route, market }: {
  replay: Awaited<ReturnType<typeof resolveUkReplay>>;
  route: string;
  market?: "uk";
}) {
  const { catalog, shownVersion, shownPeriod, cutoff, report } = replay;
  if (!catalog || !shownVersion || !shownPeriod) return null;
  return <section className="panel controls" aria-label="UK filing replay">
    <JapanDatasetControls name="UK" route={route} market={market} catalog={catalog} selected={shownVersion}
      periodEnd={shownPeriod.period_end} />
    <form action={route} className={styles.cutoffForm}>
      <div className="controls-row">
        {market && <input type="hidden" name="market" value={market} />}
        <input type="hidden" name="dataset_version" value={shownVersion.version} />
        <input type="hidden" name="period_end" value={shownPeriod.period_end} />
        <div className="field">
          <label htmlFor="uk-cutoff">Received by registry (London)</label>
          <input key={shownPeriod.period_end + (cutoff ?? "")} id="uk-cutoff" name="filed_by" type="date"
            min={shownPeriod.period_end} max={shownPeriod.reviewed_through}
            defaultValue={cutoff ?? ""} required aria-describedby="uk-coverage" />
        </div>
        <button type="submit" className="button button-primary">Apply cutoff</button>
      </div>
      <p className={styles.coverage} id="uk-coverage">
        Reports reviewed through {displayDate(shownPeriod.reviewed_through)}. A report counts from the end of the London day
        Companies House received it. Companies usually publish their reports earlier.
      </p>
    </form>
    {!report && <a className={styles.reset} href={market ? overviewLink(market) : route}>Open the active UK dataset</a>}
  </section>;
}
