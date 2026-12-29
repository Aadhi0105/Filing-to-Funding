"use client";

import { useMemo } from "react";
import { ChevronDown, ExternalLink } from "lucide-react";
import type { components } from "./api-types";
import { coverageEnd } from "./coverage";
import { MetricChart } from "./metric-chart";
import {
  basisRuns, dateLabel, displayValue, fiscalLabel, historyMetric, isBalance, labelFor, metricGroups, periodKey,
  pointBasis, statusLabel, type ChartPoint, type HistoryMetric,
} from "./metric-format";

type Model = components["schemas"];
const unitLabels: Record<string, string> = { USD: "USD millions", fraction: "Percent", x: "Multiple" };

function unavailableReasons(points: ChartPoint[]) {
  const counts = new Map<string, number>();
  for (const { status } of points) counts.set(status, (counts.get(status) || 0) + 1);
  return [...counts].map(([status, count]) => `${statusLabel(status)} (${count})`).join(" · ");
}

export function MetricHistoryPanel({ analysis, metric, periodType, switching, selected, onMetric, onPoint }: {
  analysis: Model["Analysis"] & { history?: Model["MetricHistory"] };
  metric: HistoryMetric;
  periodType: string;
  switching: boolean;
  selected?: string;
  onMetric: (metric: HistoryMetric) => void;
  onPoint: (period: string) => void;
}) {
  const { context, history } = analysis;
  const points: ChartPoint[] = history?.points || analysis.series;
  const shown = switching ? metric : history?.metric || "free_cash_flow";
  const unit = history?.unit || "USD";
  const name = labelFor(shown);
  const reported = points.filter(({ value }) => value !== null).length;
  const runs = basisRuns(points).length;
  const filings = useMemo(() => new Map([...analysis.sources, ...(history?.sources || [])]
    .map(({ accession, filing_url }) => [accession, filing_url])), [analysis.sources, history]);
  const asOf = context.filed_by
    ? `filed by ${dateLabel(context.filed_by)}` : `through ${dateLabel(coverageEnd(context))}`;

  return <section className="panel chart-panel" aria-labelledby="chart-heading" aria-busy={switching}>
    <div className="panel-heading chart-heading">
      <div><h2 id="chart-heading">{name} history</h2>
        <p>{isBalance(shown) ? `${periodType} · balance at period end` : periodType}
          {!switching && ` · ${unitLabels[unit] || unit}`}</p></div>
      <div className="chart-tools">
        {history && <div className="field">
          <label htmlFor="chart-metric">Chart metric</label>
          <div className="select-wrap"><select id="chart-metric" value={metric}
            onChange={(event) => onMetric(historyMetric(event.target.value))}>
            {metricGroups.map(([group, metrics]) => <optgroup key={group} label={group}>
              {metrics.map((item) => <option key={item} value={item}>{labelFor(item)}</option>)}
            </optgroup>)}
          </select><ChevronDown size={16} /></div>
        </div>}
        <span className="chart-badge">{context.dataset_version} · {asOf}</span>
      </div>
    </div>
    <p className="chart-summary" role="status">
      {switching ? `Loading ${name} history…` : reported === 1
        ? `1 of ${points.length} periods has a value.` : `${reported} of ${points.length} periods have a value.`}
      {!switching && runs > 1 && " The line breaks and changes color where the reporting basis changes."}
    </p>
    {switching ? <div className="chart-empty" /> : <>
      {reported ? <MetricChart points={points} unit={unit} name={name} selected={selected}
        onPoint={history ? onPoint : undefined} />
        : <div className="chart-empty"><div><p>{name} is unavailable for these periods.</p>
          <p>{unavailableReasons(points)}</p></div></div>}
      <details className="chart-details">
        <summary>View chart data</summary>
        <div className="table-wrap" tabIndex={0} role="region" aria-label={`${name} chart data`}><table>
          <thead><tr><th scope="col">Fiscal period</th><th scope="col" className="num">{name}</th>
            <th scope="col">Status</th><th scope="col">End date</th><th scope="col">Reporting basis</th>
            <th scope="col">Filings</th></tr></thead>
          <tbody>{points.map((point) => {
            const period = periodKey(point);
            const label = fiscalLabel(point.fiscal_year, point.quarter);
            return <tr key={period} data-testid="chart-data-row">
              <th scope="row">{history ? <button type="button" className="text-button" aria-pressed={selected === period}
                aria-label={`Show filing evidence for ${label}`} onClick={() => onPoint(period)}>{label}</button> : label}</th>
              <td className="num" data-value={point.value ?? ""}>{displayValue(point.value, unit, false, true)}</td>
              <td>{statusLabel(point.status)}</td>
              <td>{dateLabel(point.period_end)}</td>
              <td>{pointBasis(point)}</td>
              <td className="chart-filings">{point.source_accessions.length ? point.source_accessions.map((accession) => {
                const url = filings.get(accession);
                return url ? <a key={accession} href={url} target="_blank" rel="noreferrer">{accession}<ExternalLink size={12} /></a>
                  : <span key={accession}>{accession}</span>;
              }) : "—"}</td>
            </tr>;
          })}</tbody></table></div>
      </details>
    </>}
  </section>;
}
