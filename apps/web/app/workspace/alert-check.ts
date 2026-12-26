import "server-only";

import type { components } from "../api-types";
import { saveAlertBatch, type AlertSubscription } from "./alerts-store";
import { datasetCatalog, publishedChanges, ResearchUnavailable } from "./research-data";

type Catalog = components["schemas"]["DatasetList"];
export type AlertSnapshot = Catalog["versions"][number];

export function activeAlertSnapshot(catalog: Catalog) {
  const snapshot = catalog.versions.find(({ version }) => version === catalog.active_version);
  if (!snapshot) throw new ResearchUnavailable("The current reviewed dataset is unavailable.");
  return snapshot;
}

export function alertCatalogRolledBack(catalog: Catalog, active: AlertSnapshot) {
  return catalog.versions.some(({ version }) => BigInt(version.slice(1)) > BigInt(active.version.slice(1)));
}

function hasSnapshot(catalog: Catalog, snapshot: AlertSnapshot) {
  return catalog.versions.some(({ version, snapshot_id }) =>
    version === snapshot.version && snapshot_id === snapshot.snapshot_id);
}

export async function checkAlertSubscription(
  owner: string,
  subscription: AlertSubscription,
  catalog: Catalog,
  target: AlertSnapshot,
  { loadChanges = publishedChanges, background = false } = {},
) {
  const from = BigInt(subscription.cursor_version.slice(1));
  if (BigInt(target.version.slice(1)) < from || alertCatalogRolledBack(catalog, target)) {
    return { status: "older" } as const;
  }
  const baseline = catalog.versions.find(({ version }) => version === subscription.cursor_version);
  if (baseline?.snapshot_id !== subscription.cursor_snapshot_id) {
    throw new ResearchUnavailable("The original alert baseline is unavailable. Restart from the active snapshot to resume checks.");
  }
  if (target.version === baseline.version) return { status: "current" } as const;
  // Follow the catalog's next retained release. Published version numbers can have gaps.
  const next = catalog.versions.reduce((first, candidate) => {
    const number = BigInt(candidate.version.slice(1));
    return number > from && number < BigInt(first.version.slice(1)) ? candidate : first;
  }, target);

  const changes = await loadChanges(baseline.version, next.version);
  const confirmed = await datasetCatalog();
  const active = activeAlertSnapshot(confirmed);
  if (changes.from_snapshot_id !== baseline.snapshot_id || changes.to_snapshot_id !== next.snapshot_id ||
      active.version !== target.version || active.snapshot_id !== target.snapshot_id ||
      alertCatalogRolledBack(confirmed, active) || !hasSnapshot(confirmed, baseline) || !hasSnapshot(confirmed, next)) {
    throw new ResearchUnavailable("The published catalog changed during this check. Try again.");
  }
  const count = await saveAlertBatch(owner, subscription, {
    cursor_version: next.version,
    cursor_snapshot_id: next.snapshot_id,
  }, changes.events, background);
  return count === null
    ? { status: "changed" } as const
    : { status: "advanced", count, remaining: next.version !== target.version } as const;
}
