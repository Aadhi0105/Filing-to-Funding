"use server";

import { revalidatePath } from "next/cache";
import { alertSubscription, disableAlerts, markAlertsRead, saveAlertBatch, setAlertSubscription } from "./alerts-store";
import { mutationOwner, workspaceUuid } from "./mutation-auth";
import { datasetCatalog, publishedChanges, ResearchUnavailable } from "./research-data";

export type AlertState = { message?: string; error?: string };

function failure(error: unknown): AlertState {
  return { error: error instanceof ResearchUnavailable ? error.message : "The alerts request could not be completed. Try again." };
}

export async function saveAlertPreferences(_: AlertState, form: FormData): Promise<AlertState> {
  try {
    const owner = await mutationOwner("alerts");
    const watchlist_id = String(form.get("watchlist") ?? "");
    const filings = form.has("filings");
    const metrics = form.has("metrics");
    if (!workspaceUuid.test(watchlist_id) || (!filings && !metrics)) {
      throw new ResearchUnavailable("Choose a watchlist and at least one alert type.");
    }
    const catalog = await datasetCatalog();
    const latest = catalog.versions.find(({ version }) => version === catalog.active_version);
    if (!latest) throw new ResearchUnavailable("The current reviewed dataset is unavailable.");
    const updated = await setAlertSubscription(owner, { watchlist_id, filings, metrics },
      { cursor_version: latest.version, cursor_snapshot_id: latest.snapshot_id }, form.get("intent") === "reset");
    if (!updated) throw new ResearchUnavailable("The selected watchlist is unavailable.");
    revalidatePath("/workspace/alerts");
    return { message: "Alert preferences saved." };
  } catch (error) {
    return failure(error);
  }
}

export async function refreshAlerts(_: AlertState, _form: FormData): Promise<AlertState> {
  try {
    const owner = await mutationOwner("alerts");
    const preference = await alertSubscription(owner);
    if (!preference) return { message: "Enable alerts to check for changes." };
    const catalog = await datasetCatalog();
    const latest = catalog.versions.find(({ version }) => version === catalog.active_version);
    const baseline = catalog.versions.find(({ version }) => version === preference.cursor_version);
    if (!latest) throw new ResearchUnavailable("The current reviewed dataset is unavailable.");
    if (BigInt(latest.version.slice(1)) < BigInt(preference.cursor_version.slice(1))) {
      return { message: "The active snapshot is older than your alert baseline. Your baseline is unchanged." };
    }
    if (baseline?.snapshot_id !== preference.cursor_snapshot_id) {
      throw new ResearchUnavailable("The original alert baseline is unavailable. Restart from the active snapshot to resume checks.");
    }
    if (latest.version === baseline.version) return { message: "No new reviewed snapshot since the last check." };
    const changes = await publishedChanges(baseline.version, latest.version);
    if (changes.from_snapshot_id !== baseline.snapshot_id || changes.to_snapshot_id !== latest.snapshot_id) {
      throw new ResearchUnavailable("The published catalog changed during this check. Try again.");
    }
    const count = await saveAlertBatch(owner, preference, {
      cursor_version: latest.version, cursor_snapshot_id: latest.snapshot_id,
    }, changes.events);
    revalidatePath("/workspace/alerts");
    if (count === null) return { message: "Your alert settings or inbox changed during this check. Check again for the latest updates." };
    return { message: count ? `${count} new ${count === 1 ? "alert" : "alerts"}.` : "No matching alerts in the new reviewed snapshot." };
  } catch (error) {
    return failure(error);
  }
}

export async function changeInbox(_: AlertState, form: FormData): Promise<AlertState> {
  try {
    const owner = await mutationOwner("alerts");
    if (form.get("intent") === "disable") await disableAlerts(owner);
    else if (form.get("intent") === "read") await markAlertsRead(owner);
    else throw new ResearchUnavailable("Choose an available inbox action.");
    revalidatePath("/workspace/alerts");
    return {};
  } catch (error) {
    return failure(error);
  }
}
