import "server-only";

import type { components } from "../api-types";
import { hostedAnalystPilot } from "../analyst-auth";
import { withAnalystOwner } from "./personal-workspace";

type Model = components["schemas"];
type AlertEvent = Model["PublishedFilingEvent"] | Model["VerifiedMetricEvent"];
export type AlertDelivery = "on_open" | "on_publish";

export type AlertSubscription = {
  delivery: AlertDelivery;
  watchlist_id: string;
  filings: boolean;
  metrics: boolean;
  cursor_version: string;
  cursor_snapshot_id: string;
  generation: string;
};
type Baseline = Pick<AlertSubscription, "cursor_version" | "cursor_snapshot_id">;
type Preferences = Pick<AlertSubscription, "watchlist_id" | "filings" | "metrics">;

export function alertSubscription(owner: string) {
  return withAnalystOwner(owner, async (database) => (await database.query<AlertSubscription>(
    `SELECT watchlist_id, filings, metrics, delivery, cursor_version, cursor_snapshot_id, generation
     FROM analyst.alert_subscription WHERE owner_id = $1`, [owner],
  )).rows[0]);
}

export function alertInbox(owner: string) {
  return withAnalystOwner(owner, async (database) => {
    const rows = await database.query<{
      from_version: string; to_version: string; payload: AlertEvent; read: boolean;
    }>(
      `SELECT from_version, to_version, payload, read_at IS NOT NULL AS read
       FROM analyst.research_alert
       WHERE owner_id = $1 ORDER BY created_at DESC, event_key LIMIT 50`,
      [owner],
    );
    const unread = await database.query<{ count: number }>(
      "SELECT count(*)::int FROM analyst.research_alert WHERE owner_id = $1 AND read_at IS NULL", [owner],
    );
    return { rows: rows.rows, unread: unread.rows[0].count };
  });
}

export function setAlertSubscription(owner: string, preferences: Preferences, baseline: Baseline, reset: boolean) {
  return withAnalystOwner(owner, async (database) => {
    const result = await database.query(
      `INSERT INTO analyst.alert_subscription AS active
         (owner_id, watchlist_id, filings, metrics, cursor_version, cursor_snapshot_id)
       SELECT $1, id, $3, $4, $5, $6 FROM analyst.watchlist WHERE owner_id = $1 AND id = $2
       ON CONFLICT (owner_id) DO UPDATE SET
         watchlist_id = EXCLUDED.watchlist_id, filings = EXCLUDED.filings, metrics = EXCLUDED.metrics,
         cursor_version = EXCLUDED.cursor_version, cursor_snapshot_id = EXCLUDED.cursor_snapshot_id,
         generation = gen_random_uuid()
       WHERE $7 OR (active.watchlist_id, active.filings, active.metrics) IS DISTINCT FROM
         (EXCLUDED.watchlist_id, EXCLUDED.filings, EXCLUDED.metrics)
       RETURNING owner_id`,
      [owner, preferences.watchlist_id, preferences.filings, preferences.metrics,
       baseline.cursor_version, baseline.cursor_snapshot_id, reset],
    );
    if (result.rowCount) return true;
    return (await database.query(
      "SELECT 1 FROM analyst.watchlist WHERE owner_id = $1 AND id = $2", [owner, preferences.watchlist_id],
    )).rowCount === 1;
  });
}

export function setAlertDelivery(owner: string, delivery: AlertDelivery) {
  return withAnalystOwner(owner, async (database) => (await database.query(
    `UPDATE analyst.alert_subscription
     SET delivery = $2, generation = CASE WHEN delivery <> $2 THEN gen_random_uuid() ELSE generation END
     WHERE owner_id = $1`, [owner, delivery],
  )).rowCount === 1);
}

export function saveAlertBatch(
  owner: string, subscription: AlertSubscription, next: Baseline, events: AlertEvent[], background: boolean,
) {
  return withAnalystOwner(owner, async (database) => {
    const advanced = await database.query<Preferences>(
      `UPDATE analyst.alert_subscription SET cursor_version = $5, cursor_snapshot_id = $6
       WHERE owner_id = $1 AND generation = $2 AND cursor_version = $3 AND cursor_snapshot_id = $4
         AND (NOT $7::boolean OR delivery = 'on_publish')
         ${hostedAnalystPilot() ? `AND EXISTS (
           SELECT 1 FROM analyst.pilot_admission
           WHERE owner_id = $1 AND revoked_at IS NULL AND expires_at > now()
         )` : ""}
       RETURNING watchlist_id, filings, metrics`,
      [owner, subscription.generation, subscription.cursor_version, subscription.cursor_snapshot_id,
       next.cursor_version, next.cursor_snapshot_id, background],
    );
    if (!advanced.rowCount) return null;

    const preferences = advanced.rows[0];
    const watchlist = await database.query<{ ciks: string[] }>(
      "SELECT ciks FROM analyst.watchlist WHERE owner_id = $1 AND id = $2",
      [owner, preferences.watchlist_id],
    );
    const ciks = new Set(watchlist.rows[0]?.ciks ?? []);
    const selected = events.filter((event) =>
      ciks.has(event.cik) && (event.kind === "filing" ? preferences.filings : preferences.metrics),
    );
    if (!selected.length) return 0;

    const inserted = await database.query(
      `INSERT INTO analyst.research_alert (owner_id, event_key, from_version, to_version, payload)
       SELECT $1, event->>'key', $2, $3, event FROM jsonb_array_elements($4::jsonb) AS event
       ON CONFLICT (owner_id, event_key) DO NOTHING`,
      [owner, subscription.cursor_version, next.cursor_version, JSON.stringify(selected)],
    );
    return inserted.rowCount ?? 0;
  });
}

export function disableAlerts(owner: string) {
  return withAnalystOwner(owner, (database) => database.query(
    "DELETE FROM analyst.alert_subscription WHERE owner_id = $1", [owner],
  ));
}

export function markAlertsRead(owner: string) {
  return withAnalystOwner(owner, (database) => database.query(
    "UPDATE analyst.research_alert SET read_at = clock_timestamp() WHERE owner_id = $1 AND read_at IS NULL", [owner],
  ));
}
