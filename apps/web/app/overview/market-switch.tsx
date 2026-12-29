"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { filingMarkets, marketFilters, marketLink, type FilingMarket, type MarketPage } from "./markets";

const pageKeys: Record<MarketPage, string> = { "/overview": "overview", "/": "explorer", "/data-quality": "filings" };
const storageKey = (page: MarketPage, market: FilingMarket) => `ftf:${pageKeys[page]}:${market}`;

export function MarketSwitch({ market, uk, page = "/overview" }: { market?: FilingMarket; uk: boolean; page?: MarketPage }) {
  const [restored, setRestored] = useState<Partial<Record<FilingMarket, string>>>();
  useEffect(() => {
    const saved: Partial<Record<FilingMarket, string>> = {};
    try {
      for (const key of Object.keys(filingMarkets) as FilingMarket[]) saved[key] = sessionStorage.getItem(storageKey(page, key)) ?? "";
    } catch {
      // Switching markets still works when browser storage is disabled.
    }
    setRestored(saved);
  }, [market, page]);

  return <nav className="segmented overview-market-switch" aria-label="Filing market">
    {(Object.keys(filingMarkets) as FilingMarket[]).filter((key) => key !== "uk" || uk).map((key) => {
      const label = filingMarkets[key].label;
      if (market === key) return <span key={key} aria-current="page">{label}</span>;
      if (!restored) return <span key={key} aria-disabled="true">{label}</span>;
      return <Link key={key} href={marketLink(page, key, new URLSearchParams(restored[key]))} prefetch={false}
        onNavigate={() => {
          if (!market) return;
          try {
            const selection = marketFilters(market, new URLSearchParams(window.location.search), page);
            sessionStorage.setItem(storageKey(page, market), selection.toString());
          } catch {
            // The link remains usable when browser storage is disabled.
          }
        }}>{label}</Link>;
    })}
  </nav>;
}
