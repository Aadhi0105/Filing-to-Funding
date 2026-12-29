"use client";

import { useState } from "react";
import type { components } from "../../api-types";
import { MetricChart } from "../../metric-chart";
import { dateLabel, displayValue, labelFor, statusLabel, type ChartPoint } from "../../metric-format";
import styles from "../japan/japan.module.css";

type History = components["schemas"]["UkHistory"];
type Metric = History["metrics"][number]["metric"];

export function UkHistoryPanel({ history }: { history: History }) {
  const [metric, setMetric] = useState<Metric>("operating_cash_flow");
  const { points, unit } = history.metrics.find((series) => series.metric === metric) ?? history.metrics[0];
  const name = labelFor(metric);
  const reported = points.filter((point) => point.status === "available").length;
  const breaks = points.filter((point) => point.basis_change);
  const chartPoints: ChartPoint[] = points.map((point) => {
    const year = Number(point.period_end.slice(0, 4));
    return {
      fiscal_year: year, quarter: null, label: `FY${year}`,
      period_start: point.period_start, period_end: point.period_end,
      value: point.value, status: point.status, reporting_basis: "consolidated",
      scope_key: point.scope_key ?? "Consolidated", source_accessions: [],
      basis_label: "Consolidated, as first filed" + (point.basis_change ? "\nNew line: " + point.basis_change : ""),
    };
  });

  return <section className="panel chart-panel" aria-labelledby="uk-company-history">
    <div className="panel-heading chart-heading">
      <div>
        <h2 id="uk-company-history">{history.name} · {name}</h2>
        <p>{metric === "operating_cash_flow" ? "Full year" : "Balance at year-end"} · {unit === "x" ? "Multiple" : "GBP millions"}</p>
      </div>
      <div className="chart-tools">
        <div className="field">
          <label htmlFor="uk-history-metric">Chart metric</label>
          <select id="uk-history-metric" value={metric} onChange={(event) => {
            const selected = history.metrics.find((series) => series.metric === event.target.value);
            if (selected) setMetric(selected.metric);
          }}>
            {history.metrics.map((series) => <option key={series.metric} value={series.metric}>{labelFor(series.metric)}</option>)}
          </select>
        </div>
        <span className="chart-badge">{history.dataset_version} · Received by {dateLabel(history.filed_by)} (London)</span>
      </div>
    </div>
    <p className="chart-summary" role="status">{reported} of {points.length} annual periods have a value at this cutoff.</p>
    {reported ? <MetricChart points={chartPoints} unit={unit} name={name} />
      : <div className="chart-empty"><p>{name} is unavailable at this cutoff.</p></div>}
    {breaks.length > 0 && <div className={styles.notes} role="note" aria-label="Why the line breaks">
      <strong>Why the line breaks</strong> Years on either side of a gap are not directly comparable.
      <ul>{breaks.map((point) => <li key={point.period_end}>FY{point.period_end.slice(0, 4)}: {point.basis_change}</li>)}</ul>
    </div>}
    <div className="table-wrap" tabIndex={0} role="region" aria-label={`${history.name} ${name} by year`}>
      <table className={styles.metrics}>
        <thead><tr><th scope="col">Year ended</th><th scope="col">{name}</th><th scope="col">Status</th>
          <th scope="col">Registry receipt date</th><th scope="col">Evidence</th></tr></thead>
        <tbody>{points.map((point) => <tr key={point.period_end}>
          <th scope="row">{dateLabel(point.period_end)}</th>
          <td data-value={point.value ?? ""}>{displayValue(point.value, unit, false, true)}</td>
          <td>{point.status === "not_filed_by_cutoff" ? "Not received by this cutoff" : statusLabel(point.status)}
            {point.notes.map((note) => <small key={note}>{note}</small>)}</td>
          <td>{dateLabel(point.eligible_on)}</td>
          <td>{point.citations.length ? point.citations.map((url) => {
            const page = url.split("#page=")[1];
            return <div key={url}><a href={url}>{page ? `Filing page ${page}` : "View filing"}</a></div>;
          }) : "—"}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}
