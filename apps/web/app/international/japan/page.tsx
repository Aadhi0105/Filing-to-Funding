import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Workspace } from "../../workspace";
import { japanDatasetsEnabled, japanPilotEnabled, sharedFilingsEnabled, sharedMarketOverviewEnabled } from "../../feature-flags";
import { oldPageLink, overviewLink } from "../../overview/markets";
import { japanHistory } from "./japan-api";
import { japanReportFilters, JapanReplayControls, resolveJapanReplay, type JapanSelection } from "./japan-replay";
import { JapanHistoryPanel } from "./japan-history";
import { JapanLiquidityPanels } from "./japan-liquidity";
import pilot from "./japan-v0001.json";
import styles from "./japan.module.css";

export const metadata = { title: "Japan Pilot | Filing-to-Funding" };

const route = "/international/japan";

export default async function JapanPilot({ searchParams }: { searchParams: Promise<JapanSelection> }) {
  if (!japanPilotEnabled) notFound();
  const query = await searchParams;
  if (sharedFilingsEnabled) redirect(oldPageLink("jp", query));
  const replay = await resolveJapanReplay(query);
  const { version, alert, report, parameters, cutoff } = replay;
  const points = report && parameters ? await japanHistory(parameters) : undefined;
  const history = points && (points.snapshot_id !== version?.snapshot_id || points.filed_by !== cutoff) ? null : points;

  return <Workspace route={route} snapshotLabel={"Japan pilot · " + (version?.version ?? (japanDatasetsEnabled ? "datasets" : pilot.version))}>
    <header className="page-heading">
      <div>
        <h1>Japan liquidity pilot</h1>
        <p>Compare the selected issuers using their annual securities reports.</p>
      </div>
    </header>

    {sharedMarketOverviewEnabled && report &&
      <Link className="view-link" href={overviewLink("jp", japanReportFilters(report))}>Back to Japan Overview</Link>}
    <JapanReplayControls replay={replay} route={route} />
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
