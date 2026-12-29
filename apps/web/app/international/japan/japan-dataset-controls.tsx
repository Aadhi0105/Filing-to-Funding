"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import type { components } from "../../api-types";
import type { FilingMarket } from "../../overview/markets";

const yearLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "long", timeZone: "UTC" });
type Catalog = components["schemas"]["JapanCatalog"] | components["schemas"]["UkCatalog"];
type Version = Catalog["versions"][number];

export function JapanDatasetControls({ route, market, name = "Japan", catalog, selected, periodEnd, company, filedBy }: {
  route: string;
  market?: FilingMarket;
  name?: string;
  catalog: Catalog;
  selected: Version;
  periodEnd: string;
  company?: string;
  filedBy?: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  function open(version: Version, periodEnd?: string) {
    const query = new URLSearchParams({ dataset_version: version.version });
    if (market) query.set("market", market);
    if (company) query.set("company", company);
    const period = version.periods.find((entry) => entry.period_end === periodEnd);
    if (period) {
      query.set("period_end", period.period_end);
      if (filedBy && filedBy >= period.period_end && filedBy <= period.reviewed_through) query.set("filed_by", filedBy);
    }
    startTransition(() => router.push(route + "?" + query.toString()));
  }

  return <div className="controls-row" aria-busy={pending}>
    <div className="field">
      <label htmlFor="market-version">{name} dataset</label>
      <select id="market-version" value={selected.version} disabled={!ready || pending}
        onChange={(event) => {
          const version = catalog.versions.find((entry) => entry.version === event.target.value);
          if (version) open(version, periodEnd);
        }}>
        {catalog.versions.map((version) => <option key={version.version} value={version.version}>
          {version.version} ({version.status})
        </option>)}
      </select>
    </div>
    <div className="field">
      <label htmlFor="market-period">Reporting year</label>
      <select id="market-period" value={periodEnd} disabled={!ready || pending}
        onChange={(event) => open(selected, event.target.value)}>
        {selected.periods.map((period) => <option key={period.period_end} value={period.period_end}>
          {yearLabel.format(new Date(period.period_end + "T00:00:00Z"))}
        </option>)}
      </select>
    </div>
  </div>;
}
