export const filingMarkets = {
  us: { label: "United States", region: "Americas", params: ["mode", "dataset_version", "filed_by"] },
  jp: { label: "Japan", region: "APAC", params: ["dataset_version", "period_end", "filed_by"] },
  uk: { label: "United Kingdom", region: "Europe", params: ["dataset_version", "period_end", "filed_by"] },
} as const;

export type FilingMarket = keyof typeof filingMarkets;

export function marketFilters(market: FilingMarket, search: URLSearchParams) {
  const keys: readonly string[] = filingMarkets[market].params;
  return new URLSearchParams([...search].filter(([key]) => keys.includes(key)));
}

export function overviewLink(market: FilingMarket, filters = new URLSearchParams()) {
  const query = marketFilters(market, filters);
  if (market !== "us") query.set("market", market);
  return query.size ? "/overview?" + query.toString() : "/overview";
}
