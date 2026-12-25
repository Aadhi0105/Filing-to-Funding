"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import type { components } from "../api-types";
import { hostedAnalystPilot } from "../analyst-auth";
import { pilotFundingInput } from "./funding-input";
import { deleteFunding, insertFunding } from "./funding-store";
import { labelFrom, mutationOwner, workspaceUuid } from "./mutation-auth";
import { calculatePinnedFunding, datasetCatalog, ResearchUnavailable } from "./research-data";

type ActionState = { error?: string; destination?: string };

export async function saveFunding(_: ActionState, form: FormData): Promise<ActionState> {
  let id: string;
  try {
    const owner = await mutationOwner("research");
    const name = labelFrom(form);
    const dataset = String(form.get("dataset") ?? "");
    const raw = String(form.get("inputs") ?? "");
    if (!/^v[0-9]{4,8}$/.test(dataset) || raw.length > 2048) {
      throw new ResearchUnavailable("Calculate the scenario again using a published dataset.");
    }
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new ResearchUnavailable("The scenario inputs are unavailable. Calculate it again.");
    }
    if (hostedAnalystPilot() && !pilotFundingInput(parsed, dataset)) {
      throw new ResearchUnavailable("Enter valid scenario inputs for the selected dataset.");
    }
    const inputs = parsed as components["schemas"]["ScenarioInputs"];
    const [catalog, result] = await Promise.all([datasetCatalog(), calculatePinnedFunding(dataset, inputs)]);
    const record = catalog.versions.find(({ version }) => version === dataset);
    if (!record || result.context.dataset_version !== dataset || result.context.mode !== "platform_snapshot" ||
        result.context.methodology_version !== record.methodology_version || result.context.filing_cutoff !== record.filing_cutoff) {
      throw new ResearchUnavailable("The selected published snapshot could not be verified.");
    }
    id = await insertFunding(owner, name, record.snapshot_id, inputs, result);
  } catch (error) {
    return { error: error instanceof ResearchUnavailable ? error.message : "The scenario could not be saved. Try again." };
  }
  revalidatePath("/workspace/funding");
  const destination = `/workspace/funding?saved=${id}#saved-scenario`;
  if (hostedAnalystPilot()) return { destination };
  redirect(destination);
}

export async function removeFunding(_: ActionState, form: FormData): Promise<ActionState> {
  try {
    const owner = await mutationOwner("research");
    const id = String(form.get("id") ?? "");
    if (!workspaceUuid.test(id) || !await deleteFunding(owner, id)) {
      throw new ResearchUnavailable("This saved scenario is unavailable.");
    }
  } catch (error) {
    return { error: error instanceof ResearchUnavailable ? error.message : "The scenario could not be removed." };
  }
  revalidatePath("/workspace/funding");
  if (hostedAnalystPilot()) return { destination: "/workspace/funding" };
  redirect("/workspace/funding");
}
