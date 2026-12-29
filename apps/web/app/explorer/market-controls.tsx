"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition, type FormEvent } from "react";
import { ChevronDown } from "lucide-react";
import type { components } from "../api-types";
import { dateLabel } from "../metric-format";
import { explorerLink, type FilingMarket } from "../overview/markets";

type Catalog = components["schemas"]["JapanCatalog"] | components["schemas"]["UkCatalog"];
type Version = Catalog["versions"][number];

export function MarketControls({ market, catalog, selected, periodEnd, filedBy, companies, company, cutoffLabel, coverage }: {
  market: FilingMarket;
  catalog: Catalog;
  selected: Version;
  periodEnd: string;
  filedBy: string;
  /** Empty when the selected data could not be loaded. */
  companies: { ticker: string; name: string }[];
  company?: string;
  cutoffLabel: string;
  coverage: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const period = selected.periods.find((entry) => entry.period_end === periodEnd) ?? selected.periods[0];
  const known = companies.some(({ ticker }) => ticker === company);

  function open(change: { version?: Version; periodEnd?: string; filedBy?: string; company?: string }) {
    const version = change.version ?? selected;
    const query = new URLSearchParams({ dataset_version: version.version });
    const next = version.periods.find((entry) => entry.period_end === (change.periodEnd ?? period.period_end));
    if (next) {
      query.set("period_end", next.period_end);
      const cutoff = change.filedBy ?? filedBy;
      if (cutoff >= next.period_end && cutoff <= next.reviewed_through) query.set("filed_by", cutoff);
    }
    const ticker = change.company ?? company;
    if (ticker) query.set("company", ticker);
    const metric = new URLSearchParams(window.location.search).get("metric");
    if (metric) query.set("metric", metric);
    startTransition(() => router.push(explorerLink(market, query)));
  }
  function applyCutoff(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    open({ filedBy: String(new FormData(event.currentTarget).get("filed_by")) });
  }

  return <form className="panel controls market-controls" aria-label="Explorer filters" aria-busy={pending} action="/" onSubmit={applyCutoff}>
    <input type="hidden" name="market" value={market} />
    <div className="controls-row">
      {companies.length > 0 && <div className="field market-company">
        <label htmlFor="company">Company</label>
        <div className="select-wrap"><select id="company" name="company" value={known ? company : ""} disabled={!ready || pending}
          onChange={(event) => open({ company: event.target.value })}>
          {!known && <option value="">Choose a company</option>}
          {companies.map(({ ticker, name }) => <option key={ticker} value={ticker}>{ticker} — {name}</option>)}
        </select><ChevronDown size={16} /></div>
      </div>}
      <div className="field">
        <label htmlFor="dataset">Dataset</label>
        <div className="select-wrap"><select id="dataset" name="dataset_version" value={selected.version} disabled={!ready || pending}
          onChange={(event) => open({ version: catalog.versions.find(({ version }) => version === event.target.value) })}>
          {catalog.versions.slice().reverse().map(({ version, status }) =>
            <option key={version} value={version}>{version}{status === "active" ? " (active)" : ""}</option>)}
        </select><ChevronDown size={16} /></div>
      </div>
      <div className="field">
        <label htmlFor="period">Fiscal year end</label>
        <div className="select-wrap"><select id="period" name="period_end" value={period.period_end} disabled={!ready || pending}
          onChange={(event) => open({ periodEnd: event.target.value })}>
          {selected.periods.map((entry) => <option key={entry.period_end} value={entry.period_end}>
            {dateLabel(entry.period_end)}</option>)}
        </select><ChevronDown size={16} /></div>
      </div>
      <div className="field">
        <label htmlFor="filed-by">{cutoffLabel}</label>
        <input key={period.period_end + filedBy} type="date" id="filed-by" name="filed_by" defaultValue={filedBy} required
          min={period.period_end} max={period.reviewed_through} aria-describedby="explorer-coverage" />
      </div>
      <button type="submit" className="button button-primary" disabled={!ready || pending}>Apply date</button>
    </div>
    <p className="explorer-coverage" id="explorer-coverage">{coverage}</p>
  </form>;
}
