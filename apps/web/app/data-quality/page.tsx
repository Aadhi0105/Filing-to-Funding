import { ResearchWorkspace } from "../research-workspace";
import { sharedFilingsEnabled, ukMarketEnabled } from "../feature-flags";
import { MarketSwitch } from "../overview/market-switch";
import { MarketFilings } from "./market-filings";

export const metadata = { title: "Data Quality & Filing History | Filing-to-Funding" };

export default async function Page({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (!sharedFilingsEnabled) return <ResearchWorkspace page="data-quality" />;
  const query = await searchParams;
  if (query.market !== undefined && query.market !== "us") return <MarketFilings query={query} />;
  return <ResearchWorkspace page="data-quality">
    <MarketSwitch market="us" uk={ukMarketEnabled} page="/data-quality" />
    <p className="market-scope">Dates are SEC filing dates. Sources are checked daily, and new filings appear after review.</p>
  </ResearchWorkspace>;
}
