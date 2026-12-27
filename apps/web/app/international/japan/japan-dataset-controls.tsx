"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import type { components } from "../../api-types";

const yearLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "long", timeZone: "UTC" });
type Catalog = components["schemas"]["JapanCatalog"];
type Version = components["schemas"]["JapanVersion"];

export function JapanDatasetControls({ route, market, catalog, selected, periodEnd }: {
  route: string;
  market?: "jp";
  catalog: Catalog;
  selected: Version;
  periodEnd: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  function open(version: string, period?: string) {
    const query = new URLSearchParams({ dataset_version: version });
    if (market) query.set("market", market);
    if (period) query.set("period_end", period);
    startTransition(() => router.push(route + "?" + query.toString()));
  }

  return <div className="controls-row" aria-busy={pending}>
    <div className="field">
      <label htmlFor="japan-version">Japan dataset</label>
      <select id="japan-version" value={selected.version} disabled={!ready || pending}
        onChange={(event) => {
          const version = catalog.versions.find((entry) => entry.version === event.target.value);
          if (version) open(version.version,
            version.periods.some((period) => period.period_end === periodEnd) ? periodEnd : undefined);
        }}>
        {catalog.versions.map((version) => <option key={version.version} value={version.version}>
          {version.version} ({version.status})
        </option>)}
      </select>
    </div>
    <div className="field">
      <label htmlFor="japan-period">Reporting year</label>
      <select id="japan-period" value={periodEnd} disabled={!ready || pending}
        onChange={(event) => open(selected.version, event.target.value)}>
        {selected.periods.map((period) => <option key={period.period_end} value={period.period_end}>
          {yearLabel.format(new Date(period.period_end + "T00:00:00Z"))}
        </option>)}
      </select>
    </div>
  </div>;
}
