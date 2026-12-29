import { Workspace } from "../workspace";
import { displayValue } from "../metric-format";
import { OverviewCompanyCard } from "../overview-company-card";
import { displayDate, issuerEvidenceId } from "../international/japan/japan-liquidity";
import { japanReportFilters, JapanReplayControls, resolveJapanReplay, type JapanSelection } from "../international/japan/japan-replay";
import { polishedLayoutEnabled, sharedExplorerEnabled, sharedFilingsEnabled, ukMarketEnabled } from "../feature-flags";
import { MarketSwitch } from "./market-switch";
import { OldCompanyLink } from "./old-company-link";
import { companyLink, explorerLink, filingsLink, overviewLink } from "./markets";

const yenMillions = new Intl.NumberFormat("en-US");
/** Shows the currency and unit, as the U.S. cards do. */
const money = (value: number) => polishedLayoutEnabled
  ? <strong>{displayValue(String(value), "JPY_millions")}</strong> : yenMillions.format(value);
const ratio = (value: string | number) => polishedLayoutEnabled ? <strong>{value}×</strong> : value + "×";

export async function JapanOverview({ selection }: { selection: JapanSelection }) {
  const replay = await resolveJapanReplay(selection);
  const { report, alert } = replay;

  const filters = report ? japanReportFilters(report) : undefined;
  const overviewQuery = overviewLink("jp", filters).slice("/overview".length);
  return <Workspace route="/overview" overviewQuery={overviewQuery}
    filingsQuery={sharedFilingsEnabled ? filingsLink("jp", filters).slice("/data-quality".length) : undefined}
    explorerQuery={sharedExplorerEnabled ? explorerLink("jp", filters).slice(1) : undefined} snapshotLabel={report ? "Japan dataset · " + report.dataset_version : "Japan datasets"}>
    <header className="page-heading"><div>
      <h1>Overview</h1>
      <p>Review liquidity from consolidated annual securities reports in Japan.</p>
    </div></header>
    {sharedFilingsEnabled && <OldCompanyLink market="jp" filters={filters?.toString()} />}
    <MarketSwitch market="jp" uk={ukMarketEnabled} />
    <div className="research-section"><JapanReplayControls replay={replay} route="/overview" market="jp" /></div>
    {alert && <p className="panel notice error" role="alert">{alert}</p>}
    {report && <>
      <div className="research-toolbar"><p>Annual · Consolidated IFRS · JPY millions</p></div>
      <div className="cohort-grid">
        {report.issuers.map((issuer) => {
          const annual = issuer.filings.find((filing) => filing.document_type === "annual");
          return <OverviewCompanyCard key={issuer.ticker} ticker={"TSE " + issuer.ticker} name={issuer.name}
            period={"Year ended " + displayDate(report.period.period_end)}
            note={annual ? ["Filed " + displayDate(annual.filed_on) + " (Tokyo).", issuer.scope_note].filter(Boolean).join(" ")
              : "Annual filing unavailable at this cutoff."}
            metrics={annual ? [
              { label: "Operating cash flow", value: issuer.facts.operating_cash_flow
                ? money(issuer.facts.operating_cash_flow.amount_jpy_millions) : "—" },
              { label: "Working capital", value: issuer.working_capital === null ? "—" : money(issuer.working_capital) },
              { label: "Current ratio", value: issuer.current_ratio === null ? "—" : ratio(issuer.current_ratio) },
            ] : []}
            link={sharedExplorerEnabled ? companyLink("jp", issuer.ticker, filters) : { href: "/international/japan?" + filters + "#" + issuerEvidenceId(issuer.ticker),
              label: annual ? "View filing evidence for " + issuer.ticker : "View comparison for " + issuer.ticker }}
          />;
        })}
      </div>
    </>}
  </Workspace>;
}
