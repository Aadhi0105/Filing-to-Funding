"use client";

import { useState, useTransition, type FormEvent } from "react";
import { Button } from "../../../components/ui/button";
import type { components } from "../../api-types";
import { peerDurations } from "../../peer-settings";
import { EvidenceLink, metricLabels, valueLabel } from "../research-tools/evidence";
import type { Brief, BriefOutcome } from "../../research-request";

type Model = components["schemas"];
type SnapshotChoice = Pick<Model["DatasetRecord"], "version" | "snapshot_id" | "filing_cutoff">;

const changeStatus: Record<Model["BriefRow"]["change_status"], string> = {
  not_requested: "",
  period_unavailable: "The same fiscal period was unavailable at the earlier cutoff.",
  metric_unavailable: "The metric was unavailable at one or both cutoffs.",
  incompatible: "The reporting windows or accounting scopes differ, so there is no comparable change.",
  incomplete_evidence: "The complete filing evidence needed to establish a change is unavailable.",
  unchanged: "The comparable value was unchanged between cutoffs.",
  changed: "The comparable value changed between cutoffs.",
};

const synthesisLabel: Record<Brief["synthesis"], string> = {
  local: "Rule-based synthesis",
  no_evidence: "No cited highlights available",
  model_unavailable: "Rule-based synthesis · Model unavailable",
  model_fallback: "Rule-based synthesis · Model selection could not be verified",
  model_selected: "Model-prioritized verified highlights",
};

function FilingLinks({ sources }: { sources: Model["FilingFact"][] }) {
  const byAccession = new Map(sources.map((fact) => [fact.accession, fact]));
  return <ul className="brief-evidence">{[...byAccession.values()].map((fact) => <li key={fact.accession}>
    <EvidenceLink url={fact.filing_url}>{fact.accession}</EvidenceLink> · Filed {fact.filed_on}
  </li>)}</ul>;
}

function BriefContents({ brief }: { brief: Brief }) {
  const rows = new Map(brief.rows.map((row) => [row.cik, row]));
  const title = metricLabels[brief.metric];
  return <div className="brief-results">
    <p className="research-tool-context">{brief.context.dataset_version} · Filed by {brief.context.filed_by || brief.context.filing_cutoff}
      {brief.compare_to && ` · Earlier cutoff ${brief.compare_to}`}</p>
    <p className="brief-muted">{synthesisLabel[brief.synthesis]}</p>
    {brief.highlights.length > 0 && <section aria-label="Key findings">
      <h3>Key findings</h3>
      <ul className="brief-evidence">{brief.highlights.map((item) => {
        const row = rows.get(item.cik);
        const current = row?.current;
        const metric = current?.metric;
        if (!current || !metric) return null;
        return <li key={item.id}><a className="text-button" href={`#issuer-${item.cik}`}>
          {current.company.ticker} · {item.kind === "change"
            ? `${title} moved by ${valueLabel(row?.delta ?? null, metric.unit)}`
            : `${title} ${valueLabel(metric.value, metric.unit)}`}
        </a></li>;
      })}</ul>
    </section>}
    {brief.rows.map((row) => {
      const current = row.current;
      const metric = current?.metric;
      return <article className="brief-issuer" id={`issuer-${row.cik}`} key={row.cik}>
        <h3>{current?.company.ticker ?? row.cik} · {title}</h3>
        {!current ? <p>This issuer is unavailable in the selected snapshot and cutoff.</p> : <>
          <strong className="research-tool-value">{metric ? valueLabel(metric.value, metric.unit) : "Unavailable"}</strong>
          {current.period && <p>FY{current.period.fiscal_year}{current.period.quarter ? ` Q${current.period.quarter}` : ""}
            {current.duration === "ttm" ? " · Trailing twelve months" : ""} · Period ended {current.period.period_end}</p>}
          {metric && <p>{metric.reporting_basis.replaceAll("_", " ")} · {metric.status.replaceAll("_", " ")}</p>}
          {current.sources.length > 0 && <><h4>Current filing evidence</h4><FilingLinks sources={current.sources} /></>}
          {row.change_status !== "not_requested" && <>
            <h4>Change between cutoffs</h4>
            <p>{changeStatus[row.change_status]} {row.delta !== null && metric && `Change ${valueLabel(row.delta, metric.unit)}.`}</p>
            {row.baseline?.metric && <p>Earlier value {valueLabel(row.baseline.metric.value, row.baseline.metric.unit)}</p>}
            {!!row.baseline?.sources.length && <FilingLinks sources={row.baseline.sources} />}
            {row.new_sources.length > 0 && <><h4>Newly cited in the later view</h4><FilingLinks sources={row.new_sources} /></>}
          </>}
          {row.recent_filings.length > 0 && <details><summary>Recent eligible filings</summary>
            <ul className="brief-evidence">{row.recent_filings.map((filing) => <li key={filing.accession}>
              <EvidenceLink url={filing.filing_url}>{filing.form_type} · {filing.accession}</EvidenceLink> · Filed {filing.filed_on}
            </li>)}</ul></details>}
        </>}
      </article>;
    })}
    <details><summary>View brief JSON</summary><pre>{JSON.stringify(brief, null, 2)}</pre></details>
  </div>;
}

export function BriefBuilder({ catalog, companies, modelOptIn, runBriefAction }: {
  catalog: { active_version: string; versions: SnapshotChoice[] }; companies: Model["Company"][]; modelOptIn: boolean; runBriefAction: (form: FormData) => Promise<BriefOutcome>;
}) {
  const [version, setVersion] = useState(catalog.active_version);
  const [selected, setSelected] = useState<string[]>([]);
  const [duration, setDuration] = useState("quarter");
  const [outcome, setOutcome] = useState<{ brief?: Brief; error?: string }>({});
  const [pending, start] = useTransition();
  const snapshot = catalog.versions.find((item) => item.version === version);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setOutcome({});
    start(async () => {
      try { setOutcome(await runBriefAction(form)); }
      catch { setOutcome({ error: "The brief could not run. Refresh and try again." }); }
    });
  }

  return <div className="analyst-research-grid brief-grid">
    <section className="panel analyst-research-card" aria-labelledby="brief-inputs">
      <header className="analyst-section-heading"><div><h2 id="brief-inputs">Brief inputs</h2></div></header>
      <form className="research-tool-form" method="post" onSubmit={submit}>
        <fieldset className="research-tool-form" disabled={pending}>
          <div className="analyst-comparison-fields">
            <div className="field"><label htmlFor="brief-version">Published snapshot</label><select id="brief-version" name="dataset_version"
              value={version} onChange={(event) => { setVersion(event.currentTarget.value); setOutcome({}); }}>
              {catalog.versions.map((item) => <option key={item.version}>{item.version}</option>)}
            </select></div>
            <div className="field"><label htmlFor="brief-current">Filed by (optional)</label>
              <input id="brief-current" name="filed_by" type="date" max={snapshot?.filing_cutoff} /></div>
            <div className="field"><label htmlFor="brief-earlier">Compare to earlier cutoff (optional)</label>
              <input id="brief-earlier" name="compare_to" type="date" max={snapshot?.filing_cutoff} /></div>
            <div className="field"><label htmlFor="brief-metric">Metric</label><select id="brief-metric" name="metric">
              {Object.entries(metricLabels).map(([name, label]) => <option key={name} value={name}>{label}</option>)}
            </select></div>
            <div className="field"><label htmlFor="brief-duration">Reporting period</label><select id="brief-duration" name="duration"
              value={duration} onChange={(event) => setDuration(event.currentTarget.value)}>
              {Object.entries(peerDurations).map(([name, label]) => <option key={name} value={name}>{label}</option>)}
            </select></div>
            <div className="field"><label htmlFor="brief-year">Fiscal year (optional)</label>
              <input id="brief-year" name="fiscal_year" type="number" min={1900} max={9999} placeholder="Latest eligible" /></div>
            {duration !== "annual" && <div className="field"><label htmlFor="brief-quarter">Fiscal quarter (with year)</label>
              <select id="brief-quarter" name="quarter" defaultValue=""><option value="">Latest eligible</option>
                {[1, 2, 3, 4].map((quarter) => <option value={quarter} key={quarter}>Q{quarter}</option>)}
              </select></div>}
          </div>
          <input type="hidden" name="snapshot_id" value={snapshot?.snapshot_id ?? ""} />
          <fieldset className="brief-companies"><legend>Companies · choose 2–3</legend>
            {companies.map((company) => <label key={company.cik}><input type="checkbox" name="company" value={company.cik}
              checked={selected.includes(company.cik)} disabled={selected.length === 3 && !selected.includes(company.cik)}
              onChange={(event) => setSelected(event.currentTarget.checked
                ? [...selected, company.cik] : selected.filter((candidate) => candidate !== company.cik))} />
              <span>{company.ticker} · {company.name}</span></label>)}
          </fieldset>
          {modelOptIn && <label className="brief-model"><input type="checkbox" name="use_model" />
            Let the configured model prioritize verified highlights using published figures.</label>}
          <div><Button variant="primary" type="submit" disabled={pending || selected.length < 2 || !snapshot}>
            {pending ? "Building brief…" : "Build brief"}
          </Button></div>
        </fieldset>
      </form>
    </section>
    <section className="panel analyst-research-card" aria-labelledby="brief-result" aria-busy={pending}>
      <header className="analyst-section-heading"><div><h2 id="brief-result">Cited research brief</h2></div></header>
      {outcome.error && <p className="analyst-error" role="alert">{outcome.error}</p>}
      {outcome.brief ? <div aria-live="polite"><BriefContents brief={outcome.brief} /></div>
        : !outcome.error && <p className="analyst-empty" role="status">{pending ? "Checking the selected filings…" : "Choose companies and a metric to build a brief."}</p>}
    </section>
  </div>;
}
