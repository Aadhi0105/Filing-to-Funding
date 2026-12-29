import type { ReactNode } from "react";
import type { components } from "../api-types";
import { sharedFilingsEnabled, ukMarketEnabled } from "../feature-flags";
import { japanHistory } from "../international/japan/japan-api";
import { JapanBenchmarkPanel } from "../international/japan/japan-liquidity";
import { japanReportFilters, resolveJapanReplay } from "../international/japan/japan-replay";
import { resolveUkHistory, resolveUkReplay, ukReportFilters } from "../international/uk/uk-replay";
import { dateLabel } from "../metric-format";
import { explorerLink, filingsLink, overviewLink, type FilingMarket } from "../overview/markets";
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
  benchmark?: components["schemas"]["JapanBenchmark"];
  /** Loads one company. Returns null when its history is unavailable. */
  open?: (ticker: string) => Promise<CompanyModel | null>;
};

const markets = {
  jp: {
    name: "Japan", cutoffLabel: "Filed by (Tokyo)",
    about: "Liquidity and cash flow from consolidated annual securities reports in Japan.",
    coverage: "A filing counts from the end of its Tokyo filing day.",
    rules: [
      "Amounts and ratios use the consolidated figures as filed.",
      "For a cross-market amount comparison, align the reporting period and accounting scope, then use a cited period-end FX rate for balances or a matching period rate for flows.",
      "Compare ratios only when the inputs have equivalent definitions, accounting classifications and treatment of disposals. This site does not rank companies across markets or convert currencies.",
      "JGB yields are yen sovereign benchmarks. Corporate rates also depend on the borrower, instrument, maturity and credit spread.",
    ],
    load: async (query: Query): Promise<Loaded> => {
      const { report, parameters, ...replay } = await resolveJapanReplay(query);
      return {
        ...replay, companies: report?.issuers ?? [], filters: report ? japanReportFilters(report) : undefined, benchmark: report?.benchmark,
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
    rules: [
      "Figures are consolidated amounts as first reported. Labels differ between companies.",
      "These companies were selected for their UK listing and available reports. They are not a sample of the market.",
      "There is no sterling interest-rate benchmark, and no currencies are converted.",
    ],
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
    filingsQuery={sharedFilingsEnabled && market ? filingsLink(market, filters).slice("/data-quality".length) : undefined}
    snapshotLabel={version ? "Dataset " + version : "Company datasets"}>
    <header className="page-heading"><div><h1>Company Explorer</h1><p>{about}</p></div></header>
    <MarketSwitch market={market} uk={ukMarketEnabled} page="/" />
    {children}
  </Workspace>;
}

function MarketContext({ name, rules, benchmark }: {
  name: string; rules: string[]; benchmark?: components["schemas"]["JapanBenchmark"];
}) {
  return <>
    {benchmark && <JapanBenchmarkPanel benchmark={benchmark} />}
    <section className="panel research-section" aria-labelledby="comparison-rules">
      <div className="panel-heading"><div><h2 id="comparison-rules">Comparison rules</h2>
        <p>Applies to every {name} company in this dataset.</p></div></div>
      <ul className="explorer-notes">{rules.map((rule) => <li key={rule}>{rule}</li>)}</ul>
    </section>
  </>;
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

  const { name, about, cutoffLabel, coverage, rules, load } = markets[market];
  const { catalog, shownVersion, shownPeriod, cutoff, alert, companies, filters, benchmark, open } = await load(query);
  const ticker = requested === undefined ? companies[0]?.ticker : companies.find((entry) => entry.ticker === requested)?.ticker;
  const company = ticker && open ? await open(ticker) : null;
  const pinned = new URLSearchParams(filters);
  if (ticker) pinned.set("company", ticker);
  const address = explorerLink(market, pinned);

  return <Page market={market} about={about} version={filters?.get("dataset_version") ?? undefined} filters={pinned}>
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
    {sharedFilingsEnabled && filters && <MarketContext name={name} rules={rules} benchmark={benchmark} />}
  </Page>;
}
