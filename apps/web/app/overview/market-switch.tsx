"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { filingMarkets, marketFilters, overviewLink, type FilingMarket } from "./markets";

const storageKey = (market: FilingMarket) => "ftf:overview:" + market;

export function MarketSwitch({ market }: { market: FilingMarket }) {
  const other = market === "us" ? "jp" : "us";
  const [restored, setRestored] = useState<{ market: FilingMarket; params: string }>();
  useEffect(() => {
    let params = "";
    try {
      params = sessionStorage.getItem(storageKey(other)) ?? "";
    } catch {
      // Switching markets still works when browser storage is disabled.
    }
    setRestored({ market: other, params });
  }, [other]);

  return <nav className="segmented overview-market-switch" aria-label="Filing market">
    {(Object.keys(filingMarkets) as FilingMarket[]).map((key) => {
      const current = market === key;
      const label = filingMarkets[key].label;
      if (current) return <span key={key} aria-current="page">{label}</span>;
      if (restored?.market !== key) return <span key={key} aria-disabled="true">{label}</span>;
      return <Link key={key} href={overviewLink(key, new URLSearchParams(restored.params))} prefetch={false}
        onNavigate={() => {
          try {
            const selection = marketFilters(market, new URLSearchParams(window.location.search));
            sessionStorage.setItem(storageKey(market), selection.toString());
          } catch {
            // The link remains usable when browser storage is disabled.
          }
        }}>{label}</Link>;
    })}
  </nav>;
}
