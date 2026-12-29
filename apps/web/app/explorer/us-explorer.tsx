"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlertCircle, BarChart3, Building2, CalendarDays, ChevronDown,
  Download, ExternalLink, FileText, Layers3,
} from "lucide-react";
import type { components } from "../api-types";
import { calculationSteps } from "../calculation-steps";
import { coverageEnd } from "../coverage";
import { polishedLayoutEnabled } from "../feature-flags";
import {
  basisLabels, dateLabel, displayValue, fiscalLabel, historyMetric, labelFor, periodKey, scopeLabels, statusLabel,
  type HistoryMetric,
} from "../metric-format";
import { MetricHistoryPanel } from "../metric-history";
import { DebtNotesView } from "../debt-notes-view";
import { Workspace } from "../workspace";
import { Button } from "../../components/ui/button";

type Model = components["schemas"];
type Mode = Model["Context"]["mode"];
type Duration = Model["Analysis"]["duration"];
type Context = Model["Context"];
type Period = Model["Period"];
type Metric = Model["Metric"];
type Section = "statements" | "debt";
type Settings = {
  cik: string; mode: Mode; duration: Duration; filedBy: string; version: string; period: string; section: Section;
  metric: HistoryMetric;
};
type Result = {
  analysis?: Model["Analysis"] & { history?: Model["MetricHistory"] };
  company?: Model["Company"];
  companies: Model["Company"][];
  periods: Period[];
  context: Context;
  exportUrl?: string;
};
type Loaded = {
  key: string; catalog: Model["DatasetList"]; attempt: number; context: Context; company: Model["Company"];
  companies: Model["Company"][]; periods: Period[]; path: string; params: string; share: string;
};
const base = "/api/v1";
const defaultSettings: Settings = {
  cik: "0000049826", mode: "latest", duration: "quarter", filedBy: "", version: "", period: "", section: "statements",
  metric: "free_cash_flow",
};
const modes: [Mode, string][] = [
  ["latest", "Latest reported"], ["filed_by", "Filed by date"], ["platform_snapshot", "Platform snapshot"],
];
const sections: [Section, string][] = [["statements", "Cash flow & metrics"], ["debt", "Debt & revolvers"]];
const durations: [Duration, string][] = [["quarter", "Quarter"], ["annual", "Annual"], ["ttm", "Trailing 12 months"]];
const keyMetrics = ["free_cash_flow", "operating_cash_flow", "fcf_margin", "current_ratio"];
async function request<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "The data could not be loaded.");
  }
  return response.json();
}

function initialSettings(): Settings {
  const params = new URLSearchParams(window.location.search);
  const mode = params.get("mode");
  const duration = params.get("duration");
  return {
    ...defaultSettings,
    cik: params.get("company") || defaultSettings.cik,
    mode: modes.find(([value]) => value === mode)?.[0] || defaultSettings.mode,
    duration: durations.find(([value]) => value === duration)?.[0] || defaultSettings.duration,
    filedBy: params.get("filed_by") || "",
    version: params.get("dataset_version") || "",
    period: params.get("period") || "",
    section: params.get("section") === "debt" ? "debt" : "statements",
    metric: historyMetric(params.get("metric")),
  };
}

/** Identify everything except the chart metric, which can change without reloading the period. */
function selectionKey({ metric: _, ...selection }: Settings) {
  return JSON.stringify(selection);
}

function viewParams(settings: Settings, catalog: Model["DatasetList"]) {
  const active = catalog.versions.find(({ version }) => version === catalog.active_version);
  const result = new URLSearchParams({ mode: settings.mode });
  if (settings.mode === "filed_by") result.set("filed_by", settings.filedBy || coverageEnd(active));
  if (settings.mode === "platform_snapshot") result.set("dataset_version", settings.version || catalog.active_version);
  return result;
}

/** With `markets`, an unknown company is reported. Without it, the first company is shown, as before. */
export default function UsExplorer({ markets }: { markets?: ReactNode }) {
  const strict = Boolean(markets);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [catalog, setCatalog] = useState<Model["DatasetList"]>();
  const [result, setResult] = useState<Result>();
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, retry] = useState(0);
  const [switching, setSwitching] = useState(false);
  const [evidenceFor, setEvidenceFor] = useState<{ metric: string; period?: string }>({ metric: "free_cash_flow" });
  const loaded = useRef<Loaded | null>(null);

  useEffect(() => {
    const initial = initialSettings();
    setSettings(initial);
    setEvidenceFor({ metric: initial.metric });
  }, []);
  useEffect(() => {
    const abort = new AbortController();
    request<Model["DatasetList"]>(`${base}/datasets`, abort.signal).then(setCatalog).catch((error: Error) => {
      if (!abort.signal.aborted) { setMessage(error.message); setLoading(false); }
    });
    return () => abort.abort();
  }, [attempt]);

  useEffect(() => {
    if (!settings || !catalog) return;
    const selected = settings;
    const published = catalog;
    const abort = new AbortController();
    const signal = abort.signal;
    async function loadAnalysis(selection: Loaded) {
      const params = new URLSearchParams(selection.params);
      params.set("history_metric", selected.metric);
      const analysis = await request<Model["Analysis"] & { history?: Model["MetricHistory"] }>(
        `${selection.path}/analysis?${params}`, signal,
      );
      if (signal.aborted) return;
      const share = new URLSearchParams(selection.share);
      // An API without metric history returns only the default free cash flow series.
      if (!analysis.history || selected.metric === "free_cash_flow") params.delete("history_metric");
      else share.set("metric", selected.metric);
      loaded.current = selection;
      setResult({
        context: analysis.context, company: selection.company, companies: selection.companies, periods: selection.periods,
        analysis, exportUrl: `${selection.path}/export.csv?${params}`,
      });
      window.history.replaceState(null, "", `?${share}`);
    }
    async function update() {
      setMessage("");
      const prior = loaded.current;
      try {
        if (prior?.key === selectionKey(selected) && prior.catalog === published && prior.attempt === attempt) {
          await loadAnalysis(prior);
          return;
        }
        setLoading(true);
        const params = viewParams(selected, published);
        // Debt filters select among snapshot members even before their tracked alias history.
        const debtCutoff = selected.section === "debt" && selected.mode === "filed_by";
        const available = await request<Model["CompanyList"]>(
          `${base}/companies?${debtCutoff ? "mode=latest" : params}`, signal,
        );
        const companies = available.companies;
        const issuer = companies.find(({ cik }) => cik === selected.cik) || (strict ? undefined : companies[0]);
        if (strict && companies.length && !issuer) {
          loaded.current = null;
          setResult({ context: available.context, companies, periods: [] });
          setMessage("This company is not in the selected U.S. dataset. Choose a company from the list.");
          return;
        }
        if (!issuer) {
          setResult({ context: available.context, companies, periods: [] });
          return;
        }
        if (signal.aborted) return;
        if (selected.section === "debt") {
          params.set("company", issuer.cik);
          params.set("section", "debt");
          const context = debtCutoff
            ? { ...available.context, mode: selected.mode, filed_by: params.get("filed_by") }
            : available.context;
          setResult({ context, company: issuer, companies, periods: [] });
          window.history.replaceState(null, "", `?${params}`);
          return;
        }
        params.set("duration", selected.duration);
        const share = new URLSearchParams(params);
        params.set("expected_dataset_version", available.context.dataset_version);
        const path = `${base}/companies/${issuer.cik}`;
        const { periods } = await request<Model["PeriodList"]>(`${path}/periods?${params}`, signal);
        const period = periods.find((item) => periodKey(item) === selected.period) || periods[0];
        if (!period) {
          setResult({ context: available.context, company: issuer, companies, periods });
          return;
        }
        share.set("company", issuer.cik);
        share.set("period", periodKey(period));
        params.set("fiscal_year", String(period.fiscal_year));
        if (period.quarter) params.set("quarter", String(period.quarter));
        await loadAnalysis({
          key: selectionKey({ ...selected, cik: issuer.cik, period: periodKey(period) }), catalog: published, attempt,
          context: available.context, company: issuer, companies, periods, path, params: String(params), share: String(share),
        });
      } catch (error) {
        if (!signal.aborted) {
          loaded.current = null;
          setResult(undefined);
          setMessage(error instanceof Error ? error.message : "The data could not be loaded.");
        }
      } finally {
        if (!signal.aborted) { setLoading(false); setSwitching(false); }
      }
    }
    void update();
    return () => abort.abort();
  }, [settings, catalog, attempt, strict]);

  const controls = settings || defaultSettings;
  const active = catalog?.versions.find(({ version }) => version === catalog.active_version);
  const analysis = loading ? undefined : result?.analysis;
  const history = analysis?.history;
  // A period chosen in the chart shows its own filing evidence. Otherwise use the selected period.
  const evidencePoint = !switching && evidenceFor.period && history?.metric === evidenceFor.metric
    ? history.points.find((point) => periodKey(point) === evidenceFor.period) : undefined;
  const primary = evidencePoint || analysis?.metrics.find(({ metric }) => metric === evidenceFor.metric);
  const evidencePeriod = evidencePoint || analysis?.period;
  const evidence = (evidencePoint ? history?.sources : analysis?.sources)
    ?.filter(({ fact_id }) => primary?.fact_ids.includes(fact_id)) || [];
  const steps = polishedLayoutEnabled && analysis && primary && evidencePeriod?.period_end ? calculationSteps({
    metric: evidenceFor.metric, value: primary.value, unit: "unit" in primary ? primary.unit : history?.unit ?? "USD",
    facts: evidence, duration: analysis.duration, periodEnd: evidencePeriod.period_end,
  }) : [];
  const company = loading ? undefined : result?.company;
  const hasDebtNotes = catalog?.versions.some(({ version, reviewed_debt_notes }) =>
    version === result?.context.dataset_version && reviewed_debt_notes === true) ?? false;
  function reloadExplorer() {
    setLoading(true);
    retry((value) => value + 1);
  }
  function selectSettings(update: Partial<Settings>) {
    setSettings((current) => ({
      ...(current || defaultSettings),
      cik: result?.company?.cik || (current || defaultSettings).cik,
      period: result?.analysis ? periodKey(result.analysis.period) : (current || defaultSettings).period,
      ...update,
    }));
  }
  function change(update: Partial<Settings>) {
    setLoading(true);
    setEvidenceFor(({ metric }) => ({ metric }));
    selectSettings(update);
  }
  function selectChartMetric(metric: HistoryMetric) {
    setSwitching(true);
    setEvidenceFor({ metric });
    selectSettings({ metric });
  }
  function showEvidence(metric: string, period?: string) {
    setEvidenceFor({ metric, period });
    document.getElementById("filing-evidence")?.scrollIntoView({ block: "nearest" });
  }

  return (
    <Workspace route="/" version={result?.context.dataset_version || active?.version} catalog={catalog}
      query={controls.mode === "filed_by" && controls.filedBy
        ? `?mode=filed_by&filed_by=${controls.filedBy}`
        : controls.mode === "platform_snapshot" && (controls.version || active?.version)
          ? `?mode=platform_snapshot&dataset_version=${controls.version || active?.version}` : undefined}>
          <header className="page-heading">
            <div><h1>Company Explorer</h1><p>{controls.section === "debt"
              ? "Annual debt disclosures from qualified SEC filings."
              : "Liquidity and cash flow from qualified SEC filings."}</p></div>
            {result?.exportUrl && !loading && !switching && <Button asChild><a href={result.exportUrl}><Download size={16} /> Export CSV</a></Button>}
          </header>

          <div className="explorer-tabs">
          {markets}
          <div className="segmented explorer-sections" role="group" aria-label="Company Explorer section">
            {sections.map(([value, label]) => <button type="button" key={value} aria-pressed={controls.section === value}
              onClick={() => { if (controls.section !== value) change({ section: value }); }}>{label}</button>)}
          </div>
          </div>

          <section className="panel controls us-controls" aria-label="Explorer filters">
            <div className="controls-row">
              <div className="field">
                <label htmlFor="company">Company</label>
                <div className="select-wrap"><select id="company" value={result?.company?.cik || controls.cik}
                  onChange={(event) => change({ cik: event.target.value, period: "" })}>
                  {strict && result && !result.company && <option value={controls.cik}>Choose a company</option>}
                  {(result?.companies || []).map(({ cik, ticker, name }) =>
                    <option key={cik} value={cik}>{ticker} — {name}</option>)}
                </select><ChevronDown size={16} /></div>
              </div>
              {polishedLayoutEnabled ? <div className="field">
                <label htmlFor="view">Reporting view</label>
                <div className="select-wrap"><select id="view" value={controls.mode}
                  onChange={(event) => change({ mode: event.target.value as Mode })}>
                  {modes.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
                </select><ChevronDown size={16} /></div>
              </div> : <div className="field mode-field">
                <label id="view-label">Reporting view</label>
                <div className="segmented" role="group" aria-labelledby="view-label">
                  {modes.map(([value, name]) => <button type="button" key={value} aria-pressed={controls.mode === value}
                    onClick={() => change({ mode: value })}>{name}</button>)}
                </div>
              </div>}
              {controls.mode === "filed_by" && <div className="field">
                <label htmlFor="filed-by">Filed by date</label>
                <input type="date" id="filed-by" value={controls.filedBy || coverageEnd(active)}
                  max={coverageEnd(active)} onChange={(event) => change({ filedBy: event.target.value })} />
              </div>}
              {controls.mode === "platform_snapshot" && <div className="field">
                <label htmlFor="snapshot">Snapshot version</label>
                <div className="select-wrap"><select id="snapshot" value={controls.version || catalog?.active_version || ""}
                  onChange={(event) => change({ version: event.target.value })}>
                  {catalog?.versions.slice().reverse().map(({ version }) =>
                    <option key={version} value={version}>{version}{version === catalog.active_version ? " (active)" : ""}</option>)}
                </select><ChevronDown size={16} /></div>
              </div>}
            </div>
            {controls.section === "statements" && <div className="controls-row period-row">
              {polishedLayoutEnabled ? <div className="field">
                <label htmlFor="duration">Period type</label>
                <div className="select-wrap"><select id="duration" value={controls.duration}
                  onChange={(event) => change({ duration: event.target.value as Duration, period: "" })}>
                  {durations.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
                </select><ChevronDown size={16} /></div>
              </div> : <div className="field">
                <label id="duration-label">Period type</label>
                <div className="segmented" role="group" aria-labelledby="duration-label">
                  {durations.map(([value, name]) => <button type="button" key={value} aria-pressed={controls.duration === value}
                    onClick={() => change({ duration: value, period: "" })}>{name}</button>)}
                </div>
              </div>}
              <div className="field">
                <label htmlFor="period">Fiscal period</label>
                <div className="select-wrap"><select id="period" value={result?.analysis ? periodKey(result.analysis.period) : ""}
                  onChange={(event) => change({ period: event.target.value })}>
                  {result?.periods.map((item) => <option key={periodKey(item)} value={periodKey(item)}>
                    {fiscalLabel(item.fiscal_year, item.quarter)} · {dateLabel(item.period_end)}
                  </option>)}
                </select><ChevronDown size={16} /></div>
              </div>
            </div>}
          </section>

          {loading && <div className="panel notice" role="status">Loading the selected filing data…</div>}
          {message && !loading && <div className="panel notice error" role="alert"><AlertCircle size={20} />
            <div>{message}</div><Button onClick={reloadExplorer}>Retry</Button></div>}
          {!message && !loading && controls.section === "statements" && !analysis &&
            <div className="panel notice" role="status">No fiscal periods are available at this cutoff.</div>}
          {!message && !loading && controls.section === "debt" && !company &&
            <div className="panel notice" role="status">No reviewed companies are available at the selected cutoff.</div>}

          {company && result && <section className="issuer" aria-label="Selected company">
            <span className="issuer-icon"><Building2 size={24} /></span>
            <div><div className="issuer-title"><h2>{company.name}</h2><span className="ticker">{company.ticker}</span></div>
              {analysis && <p><CalendarDays size={15} />{fiscalLabel(analysis.period.fiscal_year, analysis.period.quarter)}
                <span>·</span> Ends {dateLabel(analysis.period.period_end)}</p>}
            </div>
            <div className="issuer-context"><Layers3 size={16} /><div>
              <strong>{modes.find(([value]) => value === result.context.mode)?.[1]}</strong>
              <span>{result.context.filed_by ? `Through ${dateLabel(result.context.filed_by)} · New York` :
                `Dataset ${result.context.dataset_version} · through ${dateLabel(coverageEnd(result.context))}`}</span>
            </div></div>
          </section>}

          {controls.section === "debt" && company && result && <DebtNotesView
            cik={company.cik} context={result.context} included={hasDebtNotes} reloadDataset={reloadExplorer} />}

          {analysis && <>
            <div className="metric-grid" aria-label="Key metrics">
              {keyMetrics.map((name) => {
                const metric = analysis.metrics.find((item) => item.metric === name);
                return metric && <button type="button" className="panel metric-card" key={name}
                  onClick={() => showEvidence(name)}>
                  <span>{labelFor(name)}</span>
                  <strong>{displayValue(metric.value, metric.unit, true)}</strong>
                  <small>{metric.status === "available" ? scopeLabels[metric.scope_key] ?? basisLabels[metric.reporting_basis] ?? metric.reporting_basis : statusLabel(metric.status)}</small>
                </button>;
              })}
            </div>

            <MetricHistoryPanel analysis={analysis} metric={controls.metric} switching={switching}
              periodType={durations.find(([value]) => value === analysis.duration)?.[1] || ""}
              selected={evidencePoint && periodKey(evidencePoint)} onMetric={selectChartMetric}
              onPoint={(period) => showEvidence(history?.metric || "free_cash_flow", period)} />

            <div className="details-grid">
              <section className="panel data-panel" aria-labelledby="metrics-heading">
                <div className="panel-heading"><div><h2 id="metrics-heading">Period metrics</h2>
                  <p>Select a metric to inspect its filing evidence.</p></div></div>
                <div className="table-wrap"><table><thead><tr><th scope="col">Metric</th><th scope="col" className="num">Value</th><th scope="col">Status</th></tr></thead>
                  <tbody>{analysis.metrics.map((metric: Metric) => <tr key={metric.metric} data-testid="metric-row">
                    <th scope="row"><button type="button" className="text-button" aria-pressed={!evidencePoint && evidenceFor.metric === metric.metric}
                      onClick={() => setEvidenceFor({ metric: metric.metric })}>{labelFor(metric.metric)}</button></th>
                    <td className="num" data-value={metric.value ?? ""}
                      title={polishedLayoutEnabled && metric.value !== null ? displayValue(metric.value, metric.unit) : undefined}>{displayValue(metric.value, metric.unit, polishedLayoutEnabled)}</td><td>{statusLabel(metric.status)}</td>
                  </tr>)}</tbody></table></div>
              </section>
              <section id="filing-evidence" className="panel data-panel sources" aria-labelledby="evidence-heading">
                <div className="panel-heading"><div><h2 id="evidence-heading">Filing evidence</h2>
                  <p aria-live="polite">{labelFor(evidenceFor.metric)} · {evidencePeriod && fiscalLabel(evidencePeriod.fiscal_year, evidencePeriod.quarter)} · {analysis.context.dataset_version}</p></div><FileText size={19} /></div>
                <div className="evidence-body">
                  {!evidence.length && <p>{statusLabel(primary?.status || "No filing evidence for this selection")}</p>}
                  {steps.length > 0 && <div className="calculation" role="group" aria-labelledby="calculation-heading">
                    <h3 id="calculation-heading">How this is calculated</h3>
                    <dl>{steps.map((step) => <div key={step.label}><dt>{step.label}</dt><dd>{step.text}</dd></div>)}</dl>
                  </div>}
                  {evidence.map((fact) => <article key={fact.fact_id} className="fact">
                    <div><strong>{labelFor(fact.concept)}</strong><span>{displayValue(fact.value, fact.unit, true)}</span></div>
                    <p>Filed {dateLabel(fact.filed_on)} · period ends {dateLabel(fact.period_end)}</p>
                    <a href={fact.filing_url} target="_blank" rel="noreferrer">{fact.accession}<ExternalLink size={13} /></a>
                    <details><summary>Source details</summary><p className="filename">{fact.source_locator}</p>
                      <p>Reported precision {fact.reported_decimals ?? "unavailable"}</p></details>
                  </article>)}
                </div>
              </section>
            </div>

            <section className="panel revisions" aria-labelledby="revision-heading">
              <div className="panel-heading"><div><h2 id="revision-heading">Filing revisions</h2>
                <p>{analysis.revisions.length ? "Original and later evidence for the selected period." :
                  catalog?.versions.find(({ version }) => version === analysis.context.dataset_version)?.annual_and_revisions === false ?
                    "Revision history is unavailable in this snapshot." : "No linked revisions for this period and view."}</p></div></div>
              {analysis.revisions.length > 0 && <div className="table-wrap"><table><thead><tr>
                <th scope="col">Measure and relationship</th><th scope="col">Earlier filing</th><th scope="col">Later filing</th></tr></thead>
                <tbody>{analysis.revisions.map((entry, index) => <tr key={`${entry.concept}-${entry.prior_accession}-${entry.later_accession}-${index}`}>
                  <th scope="row">{labelFor(entry.concept)}<small>{statusLabel(entry.relationship)}</small></th>
                  <td><a href={entry.prior_url} target="_blank" rel="noreferrer">{entry.prior_accession}</a>
                    <small>{displayValue(entry.prior_value, entry.unit, true)} · {dateLabel(entry.prior_filed_on)}</small></td>
                  <td><a href={entry.later_url} target="_blank" rel="noreferrer">{entry.later_accession}</a>
                    <small>{displayValue(entry.later_value, entry.unit, true)} · {dateLabel(entry.later_filed_on)}</small></td>
                </tr>)}</tbody></table></div>}
            </section>
          </>}
    </Workspace>
  );
}
