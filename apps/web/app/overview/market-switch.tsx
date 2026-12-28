"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { filingMarkets, marketFilters, overviewLink, type FilingMarket } from "./markets";

const storageKey = (market: FilingMarket) => "ftf:overview:" + market;

export function MarketSwitch({ market, uk }: { market: FilingMarket; uk: boolean }) {
  const [restored, setRestored] = useState<Partial<Record<FilingMarket, string>>>();
  useEffect(() => {
    const saved: Partial<Record<FilingMarket, string>> = {};
    try {
      for (const key of Object.keys(filingMarkets) as FilingMarket[]) saved[key] = sessionStorage.getItem(storageKey(key)) ?? "";
    } catch {
      // Switching markets still works when browser storage is disabled.
    }
    setRestored(saved);
  }, [market]);

  return <nav className="segmented overview-market-switch" aria-label="Filing market">
    {(Object.keys(filingMarkets) as FilingMarket[]).filter((key) => key !== "uk" || uk).map((key) => {
      const label = filingMarkets[key].label;
      if (market === key) return <span key={key} aria-current="page">{label}</span>;
      if (!restored) return <span key={key} aria-disabled="true">{label}</span>;
      return <Link key={key} href={overviewLink(key, new URLSearchParams(restored[key]))} prefetch={false}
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
