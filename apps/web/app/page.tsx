import { MarketExplorer } from "./explorer/market-explorer";
import UsExplorer from "./explorer/us-explorer";
import { sharedExplorerEnabled } from "./feature-flags";

export default async function Page({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (!sharedExplorerEnabled) return <UsExplorer />;
  return <MarketExplorer query={await searchParams} />;
}
