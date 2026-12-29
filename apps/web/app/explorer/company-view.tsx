"use client";

import { useEffect, useState } from "react";
import { Building2, CalendarDays, ChevronDown, ExternalLink, FileText, Layers3 } from "lucide-react";
import { MetricChart } from "../metric-chart";
import { basisRuns, dateLabel, displayValue, labelFor, periodKey } from "../metric-format";
import { derivedInputs, type CompanyModel, type Figure, type YearPoint } from "./company-model";

const defaultMetric = "operating_cash_flow";
const keyMetrics = [defaultMetric, "cash", "working_capital", "current_ratio"];
const unitLabels: Record<string, string> = { GBP_millions: "GBP millions", JPY_millions: "JPY millions", x: "Multiple" };
const shown = (point: YearPoint, unit: string) => displayValue(point.value, unit);

function pageOf(url: string) {
  const page = url.split("#page=")[1];
  return page ? `Filing page ${page}` : "View filing";
}

function FigureCell({ figure, unit }: { figure: Figure | null; unit: string }) {
  if (!figure) return <td>—</td>;
  const value = displayValue(figure.value, unit);
  return <td>{figure.url ? <a href={figure.url} target="_blank" rel="noreferrer">{value}</a> : value}<small>{figure.detail}</small></td>;
}

export function CompanyView({ company, address, metric: requested }: {
  company: CompanyModel; address: string; metric?: string;
}) {
  const known = (name?: string) => company.series.some((series) => series.metric === name);
  const [metric, setMetric] = useState(known(requested) ? requested! : defaultMetric);
  const [evidenceFor, setEvidenceFor] = useState<{ metric: string; end: string }>({ metric, end: company.selected.end });

  // Keep every choice in the address, so a copied link opens the same figures.
  useEffect(() => {
    window.history.replaceState(null, "", address + (metric === defaultMetric ? "" : "&metric=" + metric));
  }, [address, metric]);

  const pointAt = (name: string, end: string) => {
    const series = company.series.find((entry) => entry.metric === name);
    const point = series?.points.find((entry) => entry.period_end === end);
    return series && point ? { series, point } : undefined;
  };
  const { points, unit, breaks } = company.series.find((series) => series.metric === metric) ?? company.series[0];
  const name = labelFor(metric);
  const reported = points.filter((point) => point.value !== null).length;
  const evidence = pointAt(evidenceFor.metric, evidenceFor.end);
  const facts = (derivedInputs[evidenceFor.metric] ?? [evidenceFor.metric]).flatMap((input) => pointAt(input, evidenceFor.end) ?? [])
    .filter(({ point }) => point.citations.length > 0);
  const hasBreak = basisRuns(points).length > 1;

  function selectMetric(next: string) {
    setMetric(next);
    setEvidenceFor({ metric: next, end: company.selected.end });
  }
  function showEvidence(next: string, end: string) {
    setEvidenceFor({ metric: next, end });
    document.getElementById("filing-evidence")?.scrollIntoView({ block: "nearest" });
  }

  return <>
    <section className="issuer" aria-label="Selected company">
      <span className="issuer-icon"><Building2 size={24} /></span>
      <div><div className="issuer-title"><h2>{company.name}</h2><span className="ticker">{company.ticker}</span></div>
        <p><CalendarDays size={15} />{company.selected.label}<span>·</span> Ends {dateLabel(company.selected.end)}</p></div>
      <div className="issuer-context"><Layers3 size={16} /><div>
        <strong>{company.accounting}</strong><span>{company.cutoff}</span>
      </div></div>
    </section>

    <div className="metric-grid" aria-label="Key metrics">
      {keyMetrics.map((key) => {
        const found = pointAt(key, company.selected.end);
        return found && <button type="button" className="panel metric-card" key={key}
          onClick={() => showEvidence(key, company.selected.end)}>
          <span>{labelFor(key)}</span>
          <strong>{shown(found.point, found.series.unit)}</strong>
          <small>{found.point.value === null ? found.point.status_text : "Consolidated"}</small>
        </button>;
      })}
    </div>

    <section className="panel chart-panel" aria-labelledby="chart-heading">
      <div className="panel-heading chart-heading">
        <div><h2 id="chart-heading">{name} history</h2>
          <p>{metric === defaultMetric ? "Annual" : "Annual · balance at period end"} · {unitLabels[unit]}</p></div>
        <div className="chart-tools">
          <div className="field">
            <label htmlFor="chart-metric">Chart metric</label>
            <div className="select-wrap"><select id="chart-metric" value={metric} onChange={(event) => selectMetric(event.target.value)}>
              {company.series.map((series) => <option key={series.metric} value={series.metric}>{labelFor(series.metric)}</option>)}
            </select><ChevronDown size={16} /></div>
          </div>
          <span className="chart-badge">{company.version} · {company.cutoff}</span>
        </div>
      </div>
      <p className="chart-summary" role="status">
        {reported} of {points.length} {points.length === 1 ? "year has" : "years have"} a value.
        {hasBreak && !breaks.reasons.length && " The line breaks and changes color where the reporting basis changes."}
      </p>
      {reported ? <MetricChart points={points} unit={unit} name={name}
        selected={evidenceFor.metric === metric && evidence ? periodKey(evidence.point) : undefined}
        onPoint={(period) => {
          const point = points.find((entry) => periodKey(entry) === period);
          if (point) showEvidence(metric, point.period_end);
        }} />
        : <div className="chart-empty"><p>{name} is unavailable at this cutoff.</p></div>}
      {hasBreak && breaks.reasons.length > 0 && <div className="explorer-notes" role="note" aria-label="Why the line breaks">
        <strong>Why the line breaks</strong> {breaks.intro}
        <ul>{breaks.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
      </div>}
      <details className="chart-details">
        <summary>View chart data</summary>
        <div className="table-wrap" tabIndex={0} role="region" aria-label={`${name} chart data`}><table>
          <thead><tr><th scope="col">Fiscal year</th><th scope="col" className="num">{name}</th><th scope="col">Status</th>
            <th scope="col">End date</th><th scope="col">Availability</th><th scope="col">Filings</th></tr></thead>
          <tbody>{points.map((point) => <tr key={point.period_end} data-testid="chart-data-row">
            <th scope="row"><button type="button" className="text-button"
              aria-pressed={evidenceFor.metric === metric && evidenceFor.end === point.period_end}
              aria-label={`Show filing evidence for ${point.label}`} onClick={() => showEvidence(metric, point.period_end)}>{point.label}</button></th>
            <td className="num" data-value={point.value ?? ""}>{displayValue(point.value, unit, false, true)}</td>
            <td>{point.status_text}{point.notes.map((note) => <small key={note}>{note}</small>)}</td>
            <td>{dateLabel(point.period_end)}</td>
            <td>{point.available}</td>
            <td className="chart-filings">{point.citations.length ? point.citations.map((url) =>
              <a key={url} href={url} target="_blank" rel="noreferrer">{pageOf(url)}<ExternalLink size={12} /></a>) : "—"}</td>
          </tr>)}</tbody></table></div>
      </details>
    </section>

    <div className="details-grid">
      <section className="panel data-panel" aria-labelledby="metrics-heading">
        <div className="panel-heading"><div><h2 id="metrics-heading">Period metrics</h2>
          <p>{company.selected.label} · Select a metric to inspect its filing evidence.</p></div></div>
        <div className="table-wrap"><table><thead><tr><th scope="col">Metric</th><th scope="col" className="num">Value</th><th scope="col">Status</th></tr></thead>
          <tbody>
            {company.series.map((series) => {
              const found = pointAt(series.metric, company.selected.end);
              return found && <tr key={series.metric} data-testid="metric-row">
                <th scope="row"><button type="button" className="text-button"
                  aria-pressed={evidenceFor.metric === series.metric && evidenceFor.end === company.selected.end}
                  onClick={() => showEvidence(series.metric, company.selected.end)}>{labelFor(series.metric)}</button></th>
                <td className="num" data-value={found.point.value ?? ""}>{shown(found.point, series.unit)}</td><td>{found.point.status_text}</td>
              </tr>;
            })}
            {company.extra.map((row) => <tr key={row.label}>
              <th scope="row">{row.label}</th><td className="num">{row.value}</td><td>{row.detail}</td></tr>)}
          </tbody></table></div>
      </section>
      <section id="filing-evidence" className="panel data-panel sources" aria-labelledby="evidence-heading">
        <div className="panel-heading"><div><h2 id="evidence-heading">Filing evidence</h2>
          <p aria-live="polite">{labelFor(evidenceFor.metric)} · {evidence?.point.label} · {company.version}</p></div><FileText size={19} /></div>
        <div className="evidence-body">
          {!facts.length && <p>{evidence?.point.status_text ?? "No filing evidence for this selection"}</p>}
          {facts.map(({ series, point }) => <article key={series.metric} className="fact">
            <div><strong>{labelFor(series.metric)}</strong><span>{shown(point, series.unit)}</span></div>
            <p>{point.available} · year ended {dateLabel(point.period_end)}</p>
            {point.reported_as && <p>Reported as “{point.reported_as}”</p>}
            {point.citations.map((url) => <a key={url} href={url} target="_blank" rel="noreferrer">{pageOf(url)}<ExternalLink size={13} /></a>)}
          </article>)}
          <article className="fact">
            <div><strong>Reports for {company.selected.label}</strong></div>
            {!company.filings.length && <p>{company.filingsMissing}</p>}
            {company.filings.map((filing) => <div key={filing.key} className="explorer-filing">
              <a href={filing.url} target="_blank" rel="noreferrer">{filing.title}<ExternalLink size={13} /></a>
              {filing.detail && <p>{filing.detail}</p>}
            </div>)}
          </article>
        </div>
      </section>
    </div>

    <section className="panel revisions" aria-labelledby="revision-heading">
      <div className="panel-heading"><div><h2 id="revision-heading">Notes and later restatements</h2>
        <p>{company.revisions.length ? `A later report shows different figures for ${company.selected.label}. The original figures stay in the chart and table.`
          : company.noRevisions}</p></div></div>
      {company.revisions.length > 0 && <div className="table-wrap"><table><thead><tr>
        <th scope="col">Measure and reason</th><th scope="col">Original figure</th><th scope="col">Later figure</th></tr></thead>
        <tbody>{company.revisions.map((entry) => <tr key={entry.metric + entry.later.detail}>
          <th scope="row">{labelFor(entry.metric)}<small>{entry.reason}</small></th>
          <FigureCell figure={entry.original} unit={entry.unit} /><FigureCell figure={entry.later} unit={entry.unit} />
        </tr>)}</tbody></table></div>}
      <ul className="explorer-notes">{[...company.notes, ...company.rules].map((note) => <li key={note}>{note}</li>)}</ul>
    </section>
  </>;
}
