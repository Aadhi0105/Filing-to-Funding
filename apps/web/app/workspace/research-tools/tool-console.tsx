"use client";

import { useState, useTransition, type FormEvent } from "react";
import { Button } from "../../../components/ui/button";
import type { components } from "../../api-types";
import { polishedLayoutEnabled } from "../../feature-flags";
import { readFundingForm, withSeparators } from "../../funding-inputs";
import { labelFor } from "../../metric-format";
import { peerDurations } from "../../peer-settings";
import { EvidenceLink, dollars, metricLabels, valueLabel } from "./evidence";
import type { ResearchResult, ResearchTool, ToolOutcome } from "../../research-request";

type Model = components["schemas"];
type SnapshotChoice = Pick<Model["DatasetRecord"], "version" | "snapshot_id" | "filing_cutoff">;
type Issuer = Model["Company"];

const tools: Record<ResearchTool, string> = {
  search_filings: "Search filings",
  get_metric: "Get a metric",
  calculate_funding_scenario: "Calculate funding",
};

function ResultBody({ reply }: { reply: ResearchResult }) {
  if (reply.tool === "search_filings") {
    const result = reply.result;
    return <>
      <h3>{result.company.ticker} · {result.topic === "periodic" ? "Periodic filings" :
        result.topic === "revolving_credit" ? "Reviewed revolving credit" : "Reviewed debt maturities"}</h3>
      {result.filings.length ? <ul className="analyst-saved-list">
        {result.filings.map((filing) => <li key={filing.accession}>
          <EvidenceLink url={filing.filing_url}>{filing.form_type} · {filing.accession}</EvidenceLink>
          <p>Filed {filing.filed_on} · Period ended {filing.period_end}</p>
        </li>)}
      </ul> : <p>{result.status === "reviewed_note_superseded"
        ? "An eligible amendment supersedes the reviewed note." : "No eligible evidence matched the query in this snapshot."}</p>}
      {result.review && <p>Evidence review {result.review}{result.coverage ? ` · ${result.coverage.replaceAll("_", " ")}` : ""}</p>}
      {result.citations.length > 0 && <ul className="analyst-saved-list">
        {result.citations.map((citation, index) => <li key={`${citation.url}-${index}`}>
          <EvidenceLink url={citation.url}>{citation.label}</EvidenceLink> · {dollars.format(citation.amount_usd)}
        </li>)}
      </ul>}
      {result.truncated && <p>Showing the first matching results.</p>}
    </>;
  }
  if (reply.tool === "get_metric") {
    const result = reply.result;
    const metric = result.metric;
    return <>
      <h3>{result.company.ticker} · {metricLabels[result.requested_metric]}</h3>
      <strong className="research-tool-value">{metric ? valueLabel(metric.value, metric.unit) : "Unavailable"}</strong>
      {result.period && <p>FY{result.period.fiscal_year}{result.period.quarter ? ` Q${result.period.quarter}` : ""}
        {result.duration === "ttm" ? " · Trailing twelve months" : ""} · Period ended {result.period.period_end}</p>}
      {metric && <p>{metric.reporting_basis.replaceAll("_", " ")} · {metric.status.replaceAll("_", " ")}</p>}
      {!metric && <p>No eligible reporting period matched the request.</p>}
      {result.sources.length > 0 && <ul className="analyst-saved-list">{result.sources.map((fact) => <li key={fact.fact_id}>
        <EvidenceLink url={fact.filing_url}>{fact.accession}</EvidenceLink>
        <p>{labelFor(fact.concept)} · Filed {fact.filed_on} · {fact.source_locator}</p>
      </li>)}</ul>}
      {result.sources_truncated && <p>Additional source facts are available in Company Explorer.</p>}
    </>;
  }
  const result = reply.result;
  return <>
    <h3>Incremental interest</h3>
    <strong className="research-tool-value">{dollars.format(Number(result.incremental_interest_usd))}</strong>
    <p>{dollars.format(Number(result.repricing_principal_usd))} repricing principal · {result.inputs.shock_bps} bps shock · {result.inputs.horizon_years} years</p>
    {result.curve && <p><EvidenceLink url={result.curve.source_url}>Treasury observation {result.curve.observation_date}</EvidenceLink>
      {result.curve.vintage_status && ` · ${result.curve.vintage_status.replaceAll("_", " ")}`}</p>}
    {result.maturity_source && <p><EvidenceLink url={result.maturity_source.url}>
      {result.maturity_source.ticker} FY{result.maturity_source.fiscal_year} maturity evidence
    </EvidenceLink></p>}
    {result.illustrative_coupon && <p>Illustrative coupon {result.illustrative_coupon.baseline_coupon_percent}% → {result.illustrative_coupon.shocked_coupon_percent}%</p>}
    <p>{result.formula} · {result.methodology_version}</p>
  </>;
}

function ToolFields({ tool, companies }: { tool: ResearchTool; companies: Issuer[] }) {
  const [topic, setTopic] = useState("periodic");
  const [duration, setDuration] = useState("quarter");

  if (tool === "calculate_funding_scenario") {
    const funding = [
      ["principal_usd", "Principal (USD)", polishedLayoutEnabled ? "100,000,000" : "100000000"],
      polishedLayoutEnabled ? ["repricing_share", "Share repricing (%)", "25"] : ["repricing_share", "Share repricing", "0.25"],
      ["shock_bps", "Rate shock (bps)", "100"], ["horizon_years", "Horizon (years)", "1"],
    ] as const;
    return <div className="analyst-comparison-fields">
      {funding.map(([name, label, value]) => <div className="field" key={name}><label htmlFor={name}>{label}</label>
        <input id={name} name={name} defaultValue={value} required inputMode="decimal" maxLength={128}
          onBlur={polishedLayoutEnabled && name === "principal_usd" ? (event) => { event.currentTarget.value = withSeparators(event.currentTarget.value); } : undefined} />
      </div>)}
      <div className="field"><label htmlFor="tool-spread">Spread (bps, optional)</label><input id="tool-spread" name="spread_bps" inputMode="decimal" maxLength={128} /></div>
      <div className="field"><label htmlFor="tool-curve">Treasury date (optional)</label><input id="tool-curve" type="date" name="curve_date" /></div>
      <div className="field"><label htmlFor="tool-tenor">Treasury maturity</label><select id="tool-tenor" name="maturity" defaultValue="five_year">
        <option value="two_year">2-year</option><option value="five_year">5-year</option><option value="ten_year">10-year</option>
      </select></div>
    </div>;
  }

  return <>
    <div className="field"><label htmlFor="tool-company">Company</label><select id="tool-company" name="cik" required>
      {companies.map((issuer) => <option key={issuer.cik} value={issuer.cik}>{issuer.ticker} · {issuer.name}</option>)}
    </select></div>
    {tool === "search_filings" ? <>
      <div className="field"><label htmlFor="tool-topic">Filing scope</label><select id="tool-topic" name="topic"
        value={topic} onChange={(event) => setTopic(event.currentTarget.value)}>
        <option value="periodic">Periodic filings</option><option value="debt_maturities">Reviewed debt maturities</option>
        <option value="revolving_credit">Reviewed revolving credit</option>
      </select></div>
      {topic === "periodic" && <div className="analyst-comparison-fields">
        <div className="field"><label htmlFor="tool-form">Form type</label><select id="tool-form" name="filing_form">
          <option value="">Any periodic form</option>{["10-K", "10-K/A", "10-Q", "10-Q/A"].map((form) => <option key={form}>{form}</option>)}
        </select></div>
        <div className="field"><label htmlFor="tool-search">Filing metadata (optional)</label>
          <input id="tool-search" name="query" maxLength={80} placeholder="Accession or date" />
        </div>
      </div>}
    </> : <div className="analyst-comparison-fields">
      <div className="field"><label htmlFor="tool-metric">Metric</label><select id="tool-metric" name="metric">
        {Object.entries(metricLabels).map(([name, title]) => <option key={name} value={name}>{title}</option>)}
      </select></div>
      <div className="field"><label htmlFor="tool-duration">Reporting period</label><select id="tool-duration" name="duration"
        value={duration} onChange={(event) => setDuration(event.currentTarget.value)}>
        {Object.entries(peerDurations).map(([name, title]) => <option key={name} value={name}>{title}</option>)}
      </select></div>
      <div className="field"><label htmlFor="tool-year">Fiscal year (optional)</label><input
        id="tool-year" name="fiscal_year" type="number" min={1900} max={9999} placeholder="Latest eligible" /></div>
      {duration !== "annual" && <div className="field"><label htmlFor="tool-quarter">Fiscal quarter (with year)</label>
        <select id="tool-quarter" name="quarter" defaultValue=""><option value="">Latest eligible</option>
          {[1, 2, 3, 4].map((quarter) => <option value={quarter} key={quarter}>Q{quarter}</option>)}
        </select>
      </div>}
    </div>}
  </>;
}

export function ToolConsole({ catalog, companies, runToolAction }: {
  catalog: { active_version: string; versions: SnapshotChoice[] }; companies: Issuer[]; runToolAction: (form: FormData) => Promise<ToolOutcome>;
}) {
  const [version, setVersion] = useState(catalog.active_version);
  const [tool, setTool] = useState<ResearchTool>("search_filings");
  const [outcome, setOutcome] = useState<{ result?: ResearchResult; error?: string }>({});
  const [pending, start] = useTransition();
  const chosen = catalog.versions.find((snapshot) => snapshot.version === version);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const invalid = polishedLayoutEnabled && readFundingForm(form);
    if (invalid) {
      setOutcome({ error: invalid });
      return;
    }
    setOutcome({});
    start(async () => {
      try {
        setOutcome(await runToolAction(form));
      } catch {
        setOutcome({ error: "The tool could not run. Refresh the local preview and try again." });
      }
    });
  }

  return <div className="analyst-research-grid">
    <section className="panel analyst-research-card" aria-labelledby="tool-settings">
      <header className="analyst-section-heading"><div><h2 id="tool-settings">Tool inputs</h2></div></header>
      <form className="research-tool-form" method="post" onSubmit={submit}>
        <fieldset disabled={pending} className="research-tool-form">
          <div role="group" aria-label="Research tool" className="segmented">
            {(Object.keys(tools) as ResearchTool[]).map((key) => <button key={key} type="button"
              aria-pressed={key === tool} onClick={() => { setTool(key); setOutcome({}); }}>{tools[key]}</button>)}
          </div>
          <input type="hidden" name="tool" value={tool} />
          <input type="hidden" name="snapshot_id" value={chosen?.snapshot_id ?? ""} />
          <div className="analyst-comparison-fields">
            <div className="field"><label htmlFor="tool-snapshot">Published snapshot</label><select id="tool-snapshot" name="dataset_version"
              value={version} onChange={(event) => { setVersion(event.currentTarget.value); setOutcome({}); }}>
              {catalog.versions.map((item) => <option key={item.version}>{item.version}</option>)}
            </select></div>
            <div className="field"><label htmlFor="tool-cutoff">Filed by (New York, optional)</label><input
              type="date" id="tool-cutoff" name="filed_by" max={chosen?.filing_cutoff} /></div>
          </div>
          <ToolFields tool={tool} companies={companies} />
          <div><Button type="submit" variant="primary" disabled={!chosen || pending}>{pending ? "Running tool…" : "Run tool"}</Button></div>
        </fieldset>
      </form>
    </section>
    <section className="panel analyst-research-card" aria-labelledby="tool-result" aria-busy={pending}>
      <header className="analyst-section-heading"><div><h2 id="tool-result">Tool result</h2></div></header>
      {outcome.error && <p role="alert" className="analyst-error">{outcome.error}</p>}
      {outcome.result ? <div className="research-tool-result" aria-live="polite">
        <div className="research-tool-context">{outcome.result.context.dataset_version} · Filed by {outcome.result.context.filed_by || outcome.result.context.filing_cutoff}</div>
        <ResultBody reply={outcome.result} />
        <details><summary>View tool response JSON</summary><pre>{JSON.stringify(outcome.result, null, 2)}</pre></details>
      </div> : !outcome.error && <p className="analyst-empty" role="status">{pending ? "Reading the selected snapshot…" : "Run a tool to see its result and evidence."}</p>}
    </section>
  </div>;
}
