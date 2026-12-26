"use client";

import { startTransition, useActionState, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Button } from "../../components/ui/button";
import { changeInbox, refreshAlerts, saveAlertDelivery, saveAlertPreferences, type AlertState } from "./alerts-actions";
import type { AlertDelivery } from "./alerts-store";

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

export function AlertDeliveryPreferences({ delivery, publicationAvailable }: {
  delivery: AlertDelivery;
  publicationAvailable: boolean;
}) {
  const [state, action, pending] = useActionState(saveAlertDelivery, {});
  const [selected, setSelected] = useState(delivery);

  return <form className="analyst-research-form" action={action}>
    <fieldset className="analyst-alert-types">
      <legend>When to check</legend>
      <label><input type="radio" name="delivery" value="on_open" checked={selected === "on_open"}
        onChange={() => setSelected("on_open")} /> When I open the inbox</label>
      <label><input type="radio" name="delivery" value="on_publish" checked={selected === "on_publish"}
        onChange={() => setSelected("on_publish")} disabled={!publicationAvailable} /> After each reviewed publication</label>
    </fieldset>
    {delivery === "on_publish" && !publicationAvailable &&
      <p className="analyst-empty">Publication checks are paused for this workspace. Opening the inbox checks for updates.</p>}
    <Feedback {...state} />
    <div className="analyst-buttons">
      <Button type="submit" disabled={pending || selected === delivery}>Save timing</Button>
    </div>
  </form>;
}

export function CheckAlerts({ onOpen }: { onOpen: boolean }) {
  const [state, action, pending] = useActionState(refreshAlerts, {});
  const checkOnMount = useRef(onOpen);
  const started = useRef(false);
  useEffect(() => {
    if (!checkOnMount.current || started.current) return;
    started.current = true;
    const request = new FormData();
    request.set("intent", "open");
    startTransition(() => action(request));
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
