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

/** One filing history for every market, in place of the Japan Pilot and UK evidence pages. Off by default.
 *  The menu is also drawn in the browser, so this is a public setting. The build stops if the settings it needs are off. */
export const sharedFilingsEnabled = japanDatasetsEnabled && process.env.NEXT_PUBLIC_FILING_SHARED_FILINGS === "1";

/** Consistent amounts, inputs and tables, calculation steps, compact filters and the peer chart. Off by default. */
export const polishedLayoutEnabled = process.env.NEXT_PUBLIC_FILING_POLISHED_LAYOUT === "1";
