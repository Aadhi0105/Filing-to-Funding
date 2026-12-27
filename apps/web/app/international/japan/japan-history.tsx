"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import type { components } from "../../api-types";
import { MetricChart } from "../../metric-chart";
import { dateLabel, displayValue, labelFor, statusLabel, type ChartPoint } from "../../metric-format";
import styles from "./japan.module.css";

type History = components["schemas"]["JapanHistory"];
const yearEnd = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
const units = { JPY_millions: "JPY millions", x: "Multiple" };

export function JapanHistoryPanel({ history }: { history: History }) {
  const [ticker, setTicker] = useState(history.issuers[0].ticker);
  const [metric, setMetric] = useState<string>("operating_cash_flow");
  const issuer = history.issuers.find((entry) => entry.ticker === ticker) || history.issuers[0];
  const { points, unit } = issuer.metrics.find((entry) => entry.metric === metric) || issuer.metrics[0];
  const name = labelFor(metric);
  const label = (day: string) => yearEnd.format(new Date(day + "T00:00:00Z"));
  const available = points.filter((point) => point.value !== null);
  const earlier = available.filter((point) => !point.covers_cutoff);
  // Years reviewed through different days are separate views, so the chart never joins them with a line.
  const chartPoints: ChartPoint[] = points.map((point) => ({
    fiscal_year: Number(point.period_end.slice(0, 4)), quarter: null, label: label(point.period_end),
    period_start: point.period_start, period_end: point.period_end, value: point.value, status: point.status,
    reporting_basis: "consolidated", source_accessions: [],
    scope_key: point.evidence_through ? `Filings reviewed through ${dateLabel(point.evidence_through)}` : "Not reviewed yet",
  }));

  return <section className="panel chart-panel" aria-labelledby="japan-history">
    <div className="panel-heading chart-heading">
      <div><h2 id="japan-history">{name} by year</h2>
        <p>{issuer.name} · {metric === "operating_cash_flow" ? "Full year" : "Balance at year-end"} · {units[unit]}</p></div>
      <div className="chart-tools">
        <div className="field"><label htmlFor="japan-company">Company</label>
          <div className="select-wrap"><select id="japan-company" value={ticker} onChange={(event) => setTicker(event.target.value)}>
            {history.issuers.map((entry) => <option key={entry.ticker} value={entry.ticker}>{entry.name}</option>)}
          </select><ChevronDown size={16} /></div></div>
        <div className="field"><label htmlFor="japan-metric">Chart metric</label>
          <div className="select-wrap"><select id="japan-metric" value={metric} onChange={(event) => setMetric(event.target.value)}>
            {issuer.metrics.map((entry) => <option key={entry.metric} value={entry.metric}>{labelFor(entry.metric)}</option>)}
          </select><ChevronDown size={16} /></div></div>
        <span className="chart-badge">{history.dataset_version} · filed by {dateLabel(history.filed_by)} (Tokyo)</span>
      </div>
    </div>
    <p className="chart-summary" role="status">
      {available.length} of {points.length} {points.length === 1 ? "year has" : "years have"} a value.
      {earlier.map((point) => ` ${label(point.period_end)} filings were reviewed only through ${dateLabel(point.evidence_through)}. Later amendments, if any, are not included.`)}
    </p>
    {available.length ? <MetricChart points={chartPoints} unit={unit} name={name} />
      : <div className="chart-empty"><p>{name} is unavailable at this cutoff.</p></div>}
    <div className="table-wrap" tabIndex={0} role="region" aria-label={`${name} by year`}>
      <table className={styles.metrics}>
        <thead><tr><th scope="col">Year ended</th><th scope="col">{name}</th><th scope="col">Status</th>
          <th scope="col">Filings reviewed through</th><th scope="col">Evidence</th></tr></thead>
        <tbody>{points.map((point) => <tr key={point.period_end} data-testid="japan-history-row">
          <th scope="row">{dateLabel(point.period_end)}</th>
          <td data-value={point.value ?? ""}>{displayValue(point.value, unit, false, true)}</td>
          <td>{statusLabel(point.status)}</td>
          <td>{dateLabel(point.evidence_through)}{point.evidence_through && !point.covers_cutoff && <small>Earlier than the selected cutoff</small>}</td>
          <td>{point.citations.length ? point.citations.map((url) =>
            <div key={url}><a href={url}>Filing page {url.split("#page=")[1]}</a></div>) : "—"}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}
