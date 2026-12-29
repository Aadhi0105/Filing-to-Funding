import type { ReactNode } from "react";
import type { components } from "../api-types";
import { ukMarketEnabled } from "../feature-flags";
import { japanHistory } from "../international/japan/japan-api";
import { japanReportFilters, resolveJapanReplay } from "../international/japan/japan-replay";
import { resolveUkHistory, resolveUkReplay, ukReportFilters } from "../international/uk/uk-replay";
import { dateLabel } from "../metric-format";
import { explorerLink, overviewLink, type FilingMarket } from "../overview/markets";
import { MarketSwitch } from "../overview/market-switch";
import { Workspace } from "../workspace";
import type { CompanyModel } from "./company-model";
import { CompanyView } from "./company-view";
import { japanCompany } from "./japan-company";
import { MarketControls } from "./market-controls";
import UsExplorer from "./us-explorer";
import { ukCompany } from "./uk-company";

type Query = Record<string, string | string[] | undefined>;
type Loaded = {
  catalog: components["schemas"]["JapanCatalog"] | components["schemas"]["UkCatalog"] | null;
  shownVersion?: components["schemas"]["JapanVersion"] | components["schemas"]["UkVersion"];
  shownPeriod?: components["schemas"]["JapanPeriod"];
  cutoff: string | null;
  alert: string | null;
  companies: { ticker: string; name: string }[];
  filters?: URLSearchParams;
  /** Loads one company. Returns null when its history is unavailable. */
  open?: (ticker: string) => Promise<CompanyModel | null>;
};

const markets = {
  jp: {
    name: "Japan", cutoffLabel: "Filed by (Tokyo)",
    about: "Liquidity and cash flow from consolidated annual securities reports in Japan.",
    coverage: "A filing counts from the end of its Tokyo filing day.",
    load: async (query: Query): Promise<Loaded> => {
      const { report, parameters, ...replay } = await resolveJapanReplay(query);
      return {
        ...replay, companies: report?.issuers ?? [], filters: report ? japanReportFilters(report) : undefined,
        open: report && parameters && (async (ticker) => {
          const history = await japanHistory(parameters);
          return history?.snapshot_id === report.snapshot_id && history.filed_by === report.filed_by
            ? japanCompany(report, ticker, history) : null;
        }) || undefined,
      };
    },
  },
  uk: {
    name: "UK", cutoffLabel: "Received by registry (London)",
    about: "Liquidity and cash flow from consolidated annual reports filed at Companies House.",
    coverage: "A report counts from the end of the London day Companies House received it.",
    load: async (query: Query): Promise<Loaded> => {
      const { report, ...replay } = await resolveUkReplay({ ...query, company: undefined });
      return {
        ...replay, companies: report?.issuers ?? [], filters: report ? ukReportFilters(report) : undefined,
        open: report ? async (ticker) => {
          const history = await resolveUkHistory(report, ticker);
          return history && ukCompany(report, ticker, history);
        } : undefined,
      };
    },
  },
};

function Page({ market, about, version, filters, children }: {
  market?: FilingMarket; about: string; version?: string; filters?: URLSearchParams; children: ReactNode;
}) {
  const overview = market && overviewLink(market, filters).slice("/overview".length);
  return <Workspace route="/" overviewQuery={overview} explorerQuery={market && explorerLink(market, filters).slice(1)}
    snapshotLabel={version ? "Dataset " + version : "Company datasets"}>
    <header className="page-heading"><div><h1>Company Explorer</h1><p>{about}</p></div></header>
    <MarketSwitch market={market} uk={ukMarketEnabled} page="/" />
    {children}
  </Workspace>;
}

const Problem = ({ children }: { children: ReactNode }) => <p className="panel notice error" role="alert">{children}</p>;

export async function MarketExplorer({ query }: { query: Query }) {
  const { market, company: requested, metric } = query;
  if (market === undefined || market === "us") {
    return <UsExplorer markets={<MarketSwitch market="us" uk={ukMarketEnabled} page="/" />} />;
  }
  if (market !== "jp" && !(market === "uk" && ukMarketEnabled)) {
    return <Page about="Liquidity and cash flow from qualified company filings.">
      <Problem>This filing market is not available. Choose a market above.</Problem>
    </Page>;
  }

  const { name, about, cutoffLabel, coverage, load } = markets[market];
  const { catalog, shownVersion, shownPeriod, cutoff, alert, companies, filters, open } = await load(query);
  const ticker = requested === undefined ? companies[0]?.ticker : companies.find((entry) => entry.ticker === requested)?.ticker;
  const company = ticker && open ? await open(ticker) : null;
  const pinned = new URLSearchParams(filters);
  if (ticker) pinned.set("company", ticker);
  const address = explorerLink(market, pinned);

  return <Page market={market} about={about} version={filters?.get("dataset_version") ?? undefined} filters={filters}>
    {catalog && shownVersion && shownPeriod && <MarketControls market={market} catalog={catalog} selected={shownVersion}
      periodEnd={shownPeriod.period_end} filedBy={cutoff ?? shownPeriod.reviewed_through}
      companies={companies.map((entry) => ({ ticker: entry.ticker, name: entry.name }))}
      company={ticker ?? (typeof requested === "string" ? requested : undefined)} cutoffLabel={cutoffLabel}
      coverage={`Annual reports only, reviewed through ${dateLabel(shownPeriod.reviewed_through)}. ${coverage} ` +
        "Quarterly figures, free cash flow, margins, borrowing and debt notes are not covered for this market."} />}
    {alert && <Problem><span>{alert} {catalog && <a href={explorerLink(market)}>Open the active {name} dataset</a>}</span></Problem>}
    {!alert && !ticker && <Problem>This company is not in the selected {name} dataset. Choose a company from the list.</Problem>}
    {ticker && !company && <Problem>This company’s history is temporarily unavailable. Reload to try again.</Problem>}
    {company && <CompanyView key={address} company={company} address={address}
      metric={typeof metric === "string" ? metric : undefined} />}
  </Page>;
}
