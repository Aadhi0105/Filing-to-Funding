"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { companyLink, type FilingMarket } from "./markets";

/** Old evidence links name the company after the "#", which only the browser can read. */
export function OldCompanyLink({ market, filters }: { market: FilingMarket; filters?: string }) {
  const router = useRouter();
  useEffect(() => {
    const ticker = /^#issuer-(\w{2,5})$/.exec(window.location.hash)?.[1];
    if (ticker && filters) router.replace(companyLink(market, ticker, new URLSearchParams(filters)).href);
  }, [filters, market, router]);
  return null;
}
