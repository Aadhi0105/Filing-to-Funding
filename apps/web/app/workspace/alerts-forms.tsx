"use client";

import { startTransition, useActionState, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Button } from "../../components/ui/button";
import { changeInbox, refreshAlerts, saveAlertPreferences, type AlertState } from "./alerts-actions";

function Feedback({ error, message }: AlertState) {
  return <>{error && <p className="analyst-error" role="alert">{error}</p>}
    {message && <p role="status">{message}</p>}</>;
}

export function AlertPreferences({ watchlists, current }: {
  watchlists: { id: string; name: string }[];
  current?: { watchlist_id: string; filings: boolean; metrics: boolean };
}) {
  const [state, action, pending] = useActionState(saveAlertPreferences, {});
  const [watchlist, setWatchlist] = useState(current?.watchlist_id ?? "");
  const [filings, setFilings] = useState(current?.filings ?? true);
  const [metrics, setMetrics] = useState(current?.metrics ?? true);
  if (!watchlists.length) return <p className="analyst-empty"><Link className="text-button" href="/workspace#watchlists">Create a watchlist</Link> to opt in.</p>;
  return <form className="analyst-research-form" action={action}>
    <div className="field"><label htmlFor="alert-watchlist">Watchlist to follow</label>
      <select id="alert-watchlist" name="watchlist" required value={watchlist} onChange={(event) => setWatchlist(event.currentTarget.value)}>
        <option value="">Choose a watchlist</option>
        {watchlists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
      </select>
    </div>
    <fieldset className="analyst-alert-types">
      <legend>Notify me about</legend>
      <label><input name="filings" type="checkbox" checked={filings} onChange={(event) => setFilings(event.currentTarget.checked)} /> Newly published filings</label>
      <label><input name="metrics" type="checkbox" checked={metrics} onChange={(event) => setMetrics(event.currentTarget.checked)} /> Verified liquidity changes</label>
    </fieldset>
    <Feedback {...state} />
    <div className="analyst-buttons">
      <Button type="submit" variant="primary" disabled={pending}>{current ? "Save preferences" : "Enable alerts"}</Button>
      {current && <Button type="submit" name="intent" value="reset" disabled={pending}>Restart from active snapshot</Button>}
    </div>
  </form>;
}

export function CheckAlerts() {
  const [state, action, pending] = useActionState(refreshAlerts, {});
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    startTransition(() => action(new FormData()));
  }, [action]);
  return <form action={action} className="analyst-alert-control">
    <Button type="submit" disabled={pending}>{pending ? "Checking…" : "Check for updates"}</Button>
    <Feedback {...state} />
  </form>;
}

export function InboxControl({ intent }: { intent: "read" | "disable" }) {
  const [state, action, pending] = useActionState(changeInbox, {});
  return <form action={action} className="analyst-alert-control">
    <input type="hidden" name="intent" value={intent} />
    <Button type="submit" disabled={pending}>{intent === "read" ? "Mark all as read" : "Turn off alerts"}</Button>
    <Feedback {...state} />
  </form>;
}
