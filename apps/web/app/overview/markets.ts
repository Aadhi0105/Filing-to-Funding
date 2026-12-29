export const filingMarkets = {
  us: { label: "United States", region: "Americas", params: ["mode", "dataset_version", "filed_by"],
    explorerParams: ["company", "mode", "filed_by", "dataset_version", "duration", "period", "section", "metric"] },
  jp: { label: "Japan", region: "APAC", params: ["dataset_version", "period_end", "filed_by"],
    explorerParams: ["company", "dataset_version", "period_end", "filed_by", "metric"] },
  uk: { label: "United Kingdom", region: "Europe", params: ["dataset_version", "period_end", "filed_by"],
    explorerParams: ["company", "dataset_version", "period_end", "filed_by", "metric"] },
} as const;

export type FilingMarket = keyof typeof filingMarkets;
/** Pages that show one market at a time. Each keeps its own selection for every market. */
export type MarketPage = "/overview" | "/";

export function marketFilters(market: FilingMarket, search: URLSearchParams, page: MarketPage = "/overview") {
  const keys: readonly string[] = filingMarkets[market][page === "/" ? "explorerParams" : "params"];
  return new URLSearchParams([...search].filter(([key]) => keys.includes(key)));
}

/** A U.S. address names no market, so links made before other markets were added keep working. */
export function marketLink(page: MarketPage, market: FilingMarket, filters = new URLSearchParams()) {
  const query = marketFilters(market, filters, page);
  if (market !== "us") query.set("market", market);
  return query.size ? page + "?" + query.toString() : page;
}

export const overviewLink = (market: FilingMarket, filters?: URLSearchParams) => marketLink("/overview", market, filters);
export const explorerLink = (market: FilingMarket, filters?: URLSearchParams) => marketLink("/", market, filters);

/** Opens one company in Explorer with the same dataset, year and cutoff as the card. */
export function companyLink(market: FilingMarket, ticker: string, filters?: URLSearchParams) {
  const query = new URLSearchParams(filters);
  query.set("company", ticker);
  return { href: explorerLink(market, query), label: "Explore " + ticker };
}
