"use client";

import { useActionState, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button } from "../../components/ui/button";
import { peerDurations, peerMetrics } from "../peer-settings";
import type { components } from "../api-types";
import { removeResearchItem, writeComparison, writeWatchlist, type ResearchFormState } from "./research-actions";
import type { Company } from "./research-data";
import type { Watchlist } from "./workspace-research-store";

function Feedback({ error, message }: ResearchFormState) {
  return <>
    {error && <p role="alert" className="analyst-error">{error}</p>}
    {message && <p role="status">{message}</p>}
  </>;
}

function IssuerPicker({ companies, selected = [] }: { companies: Company[]; selected?: string[] }) {
  const [choices, setChoices] = useState(() => new Set(selected));
  return (
    <fieldset className="analyst-issuers">
      <legend>Companies <span>({choices.size} selected)</span></legend>
      {companies.map(({ cik, ticker, name }) => (
        <label key={cik}>
          <input name="company" type="checkbox" value={cik} checked={choices.has(cik)}
            disabled={!choices.has(cik) && choices.size >= 12} onChange={(event) => {
              const next = new Set(choices);
              if (event.currentTarget.checked) next.add(cik);
              else next.delete(cik);
              setChoices(next);
            }} />
          <span><strong>{ticker}</strong> {name}</span>
        </label>
      ))}
    </fieldset>
  );
}

export function WatchlistForm({ companies, watchlist }: { companies: Company[]; watchlist?: Watchlist }) {
  const [name, setName] = useState(watchlist?.name ?? "");
  const [pickerRevision, setPickerRevision] = useState(0);
  const [state, action, pending] = useActionState(async (previous: ResearchFormState, form: FormData) => {
    const next = await writeWatchlist(previous, form);
    if (next.message && !watchlist) {
      setName("");
      setPickerRevision((revision) => revision + 1);
    }
    return next;
  }, {});
  return <form className="analyst-research-form" action={action}>
    <h3>{watchlist ? "Edit watchlist" : "New watchlist"}</h3>
    {watchlist && <input type="hidden" name="id" value={watchlist.id} />}
    <div className="field"><label htmlFor="watchlist-name">Watchlist name</label>
      <input id="watchlist-name" name="name" maxLength={80} value={name} onChange={(event) => setName(event.currentTarget.value)} required />
    </div>
    <IssuerPicker key={pickerRevision} companies={companies} selected={watchlist?.ciks} />
    <Feedback {...state} />
    <div className="analyst-buttons">
      <Button type="submit" variant="primary" disabled={pending}>{pending ? "Saving…" : "Save watchlist"}</Button>
      {watchlist && <Button asChild><Link href="/workspace#watchlists">Cancel edit</Link></Button>}
    </div>
  </form>;
}

export function ComparisonForm({ companies, catalog, seed }: {
  companies: Company[];
  catalog: components["schemas"]["DatasetList"];
  seed?: Watchlist;
}) {
  const [state, action, pending] = useActionState(writeComparison, {});
  const router = useRouter();
  useEffect(() => {
    if (state.destination) router.push(state.destination);
  }, [router, state.destination]);
  const [version, setVersion] = useState(catalog.active_version);
  const [draft, setDraft] = useState({ name: "", metric: "free_cash_flow", duration: "quarter", period_end: "" });
  const chosen = catalog.versions.find((item) => item.version === version);
  return <form className="analyst-research-form" action={action}>
    <h3>New comparison</h3>
    {seed && <p>Companies selected from {seed.name}. <Link href="/workspace#new-comparison">Clear selection</Link></p>}
    <div className="field"><label htmlFor="comparison-name">Comparison name</label>
      <input id="comparison-name" name="name" maxLength={80} value={draft.name}
        onChange={(event) => setDraft({ ...draft, name: event.currentTarget.value })} required />
    </div>
    <div className="analyst-comparison-fields">
      <div className="field"><label htmlFor="comparison-dataset">Published dataset</label>
        <select id="comparison-dataset" name="dataset_version" value={version}
          onChange={(event) => setVersion(event.currentTarget.value)}>
          {catalog.versions.map(({ version }) => <option key={version}>{version}</option>)}
        </select>
      </div>
      <div className="field"><label htmlFor="comparison-metric">Metric</label>
        <select id="comparison-metric" name="metric" value={draft.metric}
          onChange={(event) => setDraft({ ...draft, metric: event.currentTarget.value })}>
          {Object.entries(peerMetrics).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select>
      </div>
      <div className="field"><label htmlFor="comparison-duration">Period</label>
        <select id="comparison-duration" name="duration" value={draft.duration}
          onChange={(event) => setDraft({ ...draft, duration: event.currentTarget.value })}>
          {Object.entries(peerDurations).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select>
      </div>
      <div className="field"><label htmlFor="comparison-end">Period end (optional)</label>
        <input id="comparison-end" name="period_end" type="date" max={chosen?.filing_cutoff} value={draft.period_end}
          onChange={(event) => setDraft({ ...draft, period_end: event.currentTarget.value })} />
      </div>
    </div>
    <p>Leave the period end blank to use the most common latest period end for the selected issuers.</p>
    <IssuerPicker companies={companies} selected={seed?.ciks} />
    <Feedback {...state} />
    <div><Button type="submit" variant="primary" disabled={pending}>{pending ? "Checking snapshot…" : "Save comparison"}</Button></div>
  </form>;
}

export function RemoveResearchItem({ id, kind, name }: {
  id: string; kind: "watchlist" | "comparison"; name: string;
}) {
  const [state, action, pending] = useActionState(removeResearchItem, {});
  const [confirm, setConfirm] = useState(false);
  return <form action={action} className="analyst-remove">
    <input type="hidden" name="id" value={id} />
    <input type="hidden" name="kind" value={kind} />
    {confirm ? <>
      <Button type="submit" disabled={pending}>Confirm removal</Button>
      <Button type="button" disabled={pending} onClick={() => setConfirm(false)}>Cancel</Button>
    </> : <button type="button" className="text-button" aria-label={`Remove ${name}`}
      onClick={() => setConfirm(true)}>Remove</button>}
    <Feedback {...state} />
  </form>;
}
