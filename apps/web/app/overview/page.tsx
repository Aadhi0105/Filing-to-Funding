import { notFound } from "next/navigation";
import { ResearchWorkspace } from "../research-workspace";
import { sharedMarketOverviewEnabled, ukMarketEnabled } from "../feature-flags";
import { JapanOverview } from "./japan-overview";
import { MarketSwitch } from "./market-switch";
import { UkOverview } from "./uk-overview";

export const metadata = { title: "Overview | Filing-to-Funding" };

export default async function Page({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (!sharedMarketOverviewEnabled) return <ResearchWorkspace page="overview" />;
  const query = await searchParams;
  if (query.market === "jp") return <JapanOverview selection={query} />;
  if (ukMarketEnabled && query.market === "uk") return <UkOverview selection={query} />;
  if (query.market !== undefined && query.market !== "us") notFound();
  return <ResearchWorkspace page="overview"><MarketSwitch market="us" uk={ukMarketEnabled} /></ResearchWorkspace>;
}
