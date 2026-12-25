"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { hostedAnalystPilot } from "../analyst-auth";
import { peerDurations, peerMetrics, type PeerDuration, type PeerMetric } from "../peer-settings";
import { ResearchUnavailable, companyCatalog, comparePeers } from "./research-data";
import { labelFrom, mutationOwner, workspaceUuid } from "./mutation-auth";
import { deleteWorkspaceItem, saveComparison, saveWatchlist, workspaceResearch } from "./workspace-research-store";

export type ResearchFormState = { message?: string; error?: string; destination?: string };

const cikPattern = /^[0-9]{10}$/;

function issuersFrom(form: FormData, min: number) {
  const raw = form.getAll("company");
  const ciks = Array.from(new Set(raw.map(String)));
  if (raw.length > 12 || ciks.length < min || ciks.some((cik) => !cikPattern.test(cik))) {
    throw new ResearchUnavailable(`Select between ${min} and 12 companies.`);
  }
  return ciks;
}

function formError(error: unknown): ResearchFormState {
  return { error: error instanceof ResearchUnavailable ? error.message : "The change could not be saved. Try again." };
}

export async function writeWatchlist(_: ResearchFormState, form: FormData): Promise<ResearchFormState> {
  try {
    const owner = await mutationOwner("research");
    const name = labelFrom(form);
    const ciks = issuersFrom(form, 1);
    const id = String(form.get("id") || "") || null;
    if (id && !workspaceUuid.test(id)) throw new ResearchUnavailable("This watchlist is unavailable.");

    const [{ companies }, existing] = await Promise.all([
      companyCatalog(),
      id ? workspaceResearch(owner).then((items) => items.watchlists.find((item) => item.id === id)) : undefined,
    ]);
    if (id && !existing) throw new ResearchUnavailable("This watchlist is unavailable.");
    const allowed = new Set([...companies.map((issuer) => issuer.cik), ...(existing?.ciks ?? [])]);
    if (ciks.some((cik) => !allowed.has(cik))) throw new ResearchUnavailable("A selected company is unavailable.");
    if (!await saveWatchlist(owner, name, ciks, id)) throw new ResearchUnavailable("This watchlist is unavailable.");
    revalidatePath("/workspace");
    return { message: "Watchlist saved." };
  } catch (error) {
    return formError(error);
  }
}

export async function writeComparison(_: ResearchFormState, form: FormData): Promise<ResearchFormState> {
  let id: string;
  try {
    const owner = await mutationOwner("research");
    const name = labelFrom(form);
    const ciks = issuersFrom(form, 2);
    const dataset_version = String(form.get("dataset_version") ?? "");
    const duration = String(form.get("duration") ?? "") as PeerDuration;
    const metric = String(form.get("metric") ?? "") as PeerMetric;
    const period_end = String(form.get("period_end") ?? "") || undefined;
    if (!/^v[0-9]{4,8}$/.test(dataset_version) || !Object.hasOwn(peerDurations, duration) ||
        !Object.hasOwn(peerMetrics, metric) || (period_end && !/^\d{4}-\d{2}-\d{2}$/.test(period_end))) {
      throw new ResearchUnavailable("Choose a published dataset, metric and valid period.");
    }
    const comparison = await comparePeers({ ciks, dataset_version, duration, metric, period_end });
    id = await saveComparison(owner, {
      name, ciks, dataset_version, duration, metric, period_end: comparison.period_end,
      filing_cutoff: comparison.context.filing_cutoff, methodology_version: comparison.context.methodology_version,
    });
    revalidatePath("/workspace");
  } catch (error) {
    return formError(error);
  }
  const destination = `/workspace?comparison=${id}#comparison-result`;
  if (hostedAnalystPilot()) return { destination };
  redirect(destination);
}

export async function removeResearchItem(_: ResearchFormState, form: FormData): Promise<ResearchFormState> {
  try {
    const owner = await mutationOwner("research");
    const id = String(form.get("id") ?? "");
    const kind = form.get("kind");
    if (!workspaceUuid.test(id) || (kind !== "watchlist" && kind !== "comparison") ||
        !await deleteWorkspaceItem(owner, kind, id)) {
      throw new ResearchUnavailable("This item is unavailable.");
    }
    revalidatePath("/workspace");
    return { message: "Item removed." };
  } catch (error) {
    return formError(error);
  }
}
