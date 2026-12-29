export const filingAssistantEnabled =
  process.env.NODE_ENV === "development" || process.env.NEXT_PUBLIC_FILING_ASSISTANT_ENABLED === "1";

export const analystWorkspaceEnabled = process.env.NEXT_PUBLIC_FILING_ANALYST_WORKSPACE === "1";

export const publicResearchEnabled = process.env.NEXT_PUBLIC_FILING_PUBLIC_RESEARCH_ENABLED !== "0";

export const japanPilotEnabled = process.env.NEXT_PUBLIC_FILING_JAPAN_PILOT_ENABLED === "1";

export const japanDatasetsEnabled = japanPilotEnabled && process.env.NEXT_PUBLIC_FILING_JAPAN_DATASETS === "1";

export const sharedMarketOverviewEnabled = japanDatasetsEnabled && process.env.FILING_SHARED_MARKET_OVERVIEW === "1";

/** Server only. Enable it after the API serves the UK catalog. */
export const ukMarketEnabled = sharedMarketOverviewEnabled && process.env.FILING_UK_MARKET === "1";

/** Server only. Opens Japan and UK companies in Company Explorer. Off by default. */
export const sharedExplorerEnabled = sharedMarketOverviewEnabled && process.env.FILING_SHARED_EXPLORER === "1";
