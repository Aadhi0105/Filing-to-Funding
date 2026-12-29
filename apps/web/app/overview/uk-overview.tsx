import { polishedLayoutEnabled, sharedExplorerEnabled, sharedFilingsEnabled } from "../feature-flags";
import { displayDate, issuerEvidenceId } from "../international/japan/japan-liquidity";
import { interestLabel, poundMillions, resolveUkReplay, ukReportFilters, UkReplayControls, type UkSelection } from "../international/uk/uk-replay";
import { displayValue } from "../metric-format";
import { OverviewCompanyCard } from "../overview-company-card";
import { Workspace } from "../workspace";
import { MarketSwitch } from "./market-switch";
import { OldCompanyLink } from "./old-company-link";
import { companyLink, explorerLink, filingsLink, overviewLink } from "./markets";

/** Shows the currency and unit with the published precision, as the U.S. cards do. */
const money = (value: string | null | undefined) => polishedLayoutEnabled && value
  ? <strong>{displayValue(value, "GBP_millions")}</strong> : poundMillions(value);
const ratio = (value: string | null) => value === null ? "—" : polishedLayoutEnabled ? <strong>{value}×</strong> : value + "×";

export async function UkOverview({ selection }: { selection: UkSelection }) {
  const replay = await resolveUkReplay(selection);
  const { report, alert } = replay;
  const filters = report ? ukReportFilters(report) : undefined;
  const overviewQuery = overviewLink("uk", filters).slice("/overview".length);
  return <Workspace route="/overview" overviewQuery={overviewQuery}
    filingsQuery={sharedFilingsEnabled ? filingsLink("uk", filters).slice("/data-quality".length) : undefined}
    explorerQuery={sharedExplorerEnabled ? explorerLink("uk", filters).slice(1) : undefined} snapshotLabel={report ? "UK dataset · " + report.dataset_version : "UK datasets"}>
    <header className="page-heading"><div>
      <h1>Overview</h1>
      <p>Review liquidity from consolidated annual reports filed at Companies House.</p>
    </div></header>
    {sharedFilingsEnabled && <OldCompanyLink market="uk" filters={filters?.toString()} />}
    <MarketSwitch market="uk" uk />
    <div className="research-section"><UkReplayControls replay={replay} route="/overview" market="uk" /></div>
    {alert && <p className="panel notice error" role="alert">{alert}</p>}
    {report && <>
      <div className="research-toolbar"><p>
        Annual · Consolidated IFRS · GBP millions · Listed alphabetically. Operating cash flow is not ranked because
        companies treat interest paid differently.
      </p></div>
      <div className="cohort-grid">
        {report.issuers.map((issuer) => {
          const original = issuer.reports.find((entry) => entry.report_type === "original");
          const reported = issuer.status === "reported";
          return <OverviewCompanyCard key={issuer.lei} ticker={"LSE " + issuer.ticker} name={issuer.name}
            period={"Year ended " + displayDate(report.period.period_end)}
            note={!original ? "Annual report unavailable at this cutoff."
              : [`Registry receipt date ${displayDate(original.registry_received_on)} (London).`,
                !reported && "The report was withdrawn.",
                issuer.later_comparatives.length > 0 && "A later report presents a different figure. See the evidence.",
              ].filter(Boolean).join(" ")}
            metrics={reported ? [
              { label: "Operating cash flow", value: money(issuer.facts.operating_cash_flow?.amount_gbp_millions) },
              { label: "Interest paid", value: interestLabel(issuer) },
              { label: "Working capital", value: money(issuer.working_capital) },
              { label: "Current ratio", value: ratio(issuer.current_ratio) },
            ] : []}
            link={sharedExplorerEnabled ? companyLink("uk", issuer.ticker, filters) : { href: "/international/uk?" + filters + "#" + issuerEvidenceId(issuer.ticker),
              label: (original ? "View filing evidence for " : "View comparison for ") + issuer.ticker }}
          />;
        })}
      </div>
      <p className="research-footnote">“Deducted” means interest paid lowers operating cash flow. “Not deducted” means the company
        reports interest paid under financing cash flows.</p>
    </>}
  </Workspace>;
}
