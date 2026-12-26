"use server";

import { revalidatePath } from "next/cache";
import { activeAlertSnapshot, checkAlertSubscription } from "./alert-check";
import { canReceivePublicationAlerts } from "./alert-delivery";
import { alertSubscription, disableAlerts, markAlertsRead, setAlertDelivery, setAlertSubscription } from "./alerts-store";
import { mutationOwner, workspaceUuid } from "./mutation-auth";
import { datasetCatalog, ResearchUnavailable } from "./research-data";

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
    const latest = activeAlertSnapshot(catalog);
    const updated = await setAlertSubscription(owner, { watchlist_id, filings, metrics },
      { cursor_version: latest.version, cursor_snapshot_id: latest.snapshot_id }, form.get("intent") === "reset");
    if (!updated) throw new ResearchUnavailable("The selected watchlist is unavailable.");
    revalidatePath("/workspace/alerts");
    return { message: "Alert preferences saved." };
  } catch (error) {
    return failure(error);
  }
}

export async function saveAlertDelivery(_: AlertState, form: FormData): Promise<AlertState> {
  try {
    const owner = await mutationOwner("alerts");
    const [delivery, duplicate] = form.getAll("delivery");
    if (duplicate !== undefined || (delivery !== "on_open" && delivery !== "on_publish")) {
      throw new ResearchUnavailable("Choose a delivery option.");
    }
    if (delivery === "on_publish" && !canReceivePublicationAlerts(owner)) {
      throw new ResearchUnavailable("Publication checks are currently unavailable for this workspace.");
    }
    if (!await setAlertDelivery(owner, delivery)) {
      throw new ResearchUnavailable("Enable alerts before choosing a delivery option.");
    }
    revalidatePath("/workspace/alerts");
    return { message: "Delivery timing saved." };
  } catch (error) {
    return failure(error);
  }
}

export async function refreshAlerts(_: AlertState, form: FormData): Promise<AlertState> {
  try {
    const owner = await mutationOwner("alerts");
    const preference = await alertSubscription(owner);
    if (!preference) return { message: "Enable alerts to check for changes." };
    if (form.get("intent") === "open" && preference.delivery === "on_publish" && canReceivePublicationAlerts(owner)) return {};
    const catalog = await datasetCatalog();
    const outcome = await checkAlertSubscription(owner, preference, catalog, activeAlertSnapshot(catalog));
    if (outcome.status === "older") return { message: "The dataset is rolled back. Your alert baseline is unchanged." };
    if (outcome.status === "current") return { message: "No new reviewed snapshot since the last check." };
    revalidatePath("/workspace/alerts");
    if (outcome.status === "changed") {
      return { message: "Your alert settings or inbox changed during this check. Check again for the latest updates." };
    }
    const { count } = outcome;
    const message = count ? `${count} new ${count === 1 ? "alert" : "alerts"}.` : "No matching alerts in the new reviewed snapshot.";
    return { message: outcome.remaining ? `${message} Check again to process the next reviewed release.` : message };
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
