"use server";

import { headers } from "next/headers";
import { analystSession, workspaceEnabled, workspaceSameOrigin } from "../../analyst-auth";
import type { components } from "../../api-types";
import { localResearchOrigin } from "../research-data";

type Models = components["schemas"];
export type ResearchResult = Models["SearchFilingsResponse"] | Models["GetMetricResponse"] | Models["CalculateFundingResponse"];
export type ResearchTool = ResearchResult["tool"];

const field = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

export async function runResearch(form: FormData): Promise<{ result?: ResearchResult; error?: string }> {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request) ||
      !workspaceSameOrigin(request) || !await analystSession(request)) {
    return { error: "Sign in to the local analyst workspace to run research tools." };
  }

  const version = field(form, "dataset_version");
  const snapshot = field(form, "snapshot_id");
  const cutoff = field(form, "filed_by");
  if (!/^v[0-9]{4,8}$/.test(version) || !/^[a-f0-9]{64}$/.test(snapshot) ||
      (cutoff && !/^\d{4}-\d{2}-\d{2}$/.test(cutoff))) {
    return { error: "Choose a published snapshot and a valid filing cutoff." };
  }
  const tool = field(form, "tool");
  const cik = field(form, "cik");
  const scenarios = ["principal_usd", "repricing_share", "shock_bps", "horizon_years", "maturity"] as const;
  const year = field(form, "fiscal_year");
  const quarter = field(form, "quarter");
  const topic = field(form, "topic");
  let args: Record<string, string | number | null>;

  switch (tool) {
    case "search_filings":
      args = { cik, topic, ...(topic === "periodic" ? { query: field(form, "query") || null, form: field(form, "filing_form") || null } : {}) };
      break;
    case "get_metric":
      args = { cik, metric: field(form, "metric"), duration: field(form, "duration"),
        fiscal_year: year ? Number(year) : null, quarter: quarter ? Number(quarter) : null };
      break;
    case "calculate_funding_scenario":
      args = Object.fromEntries(scenarios.map((name) => [name, field(form, name)]));
      args.spread_bps = field(form, "spread_bps") || null;
      args.curve_date = field(form, "curve_date") || null;
      break;
    default:
      return { error: "Choose one of the three approved research tools." };
  }

  const body = JSON.stringify({ tool, arguments: args });
  if (new TextEncoder().encode(body).length > 2048) return { error: "The tool inputs are too long." };
  try {
    const url = new URL("/internal/research-tools", localResearchOrigin());
    url.search = new URLSearchParams({
      dataset_version: version, snapshot_id: snapshot, ...(cutoff ? { filed_by: cutoff } : {}),
    }).toString();
    const response = await fetch(url, {
      method: "POST", body, headers: { "Content-Type": "application/json" },
      redirect: "error", cache: "no-store", signal: AbortSignal.timeout(10_000),
    });
    const data = await response.json();
    if (!response.ok) {
      return { error: typeof data?.detail === "string" ? data.detail : "Check the inputs for the selected tool." };
    }
    const result: ResearchResult = data;
    if (result.tool !== tool || result.context.dataset_version !== version || result.snapshot_id !== snapshot ||
        result.context.filed_by !== (cutoff || null) || result.contract_version !== "g10.1") {
      return { error: "The research service returned a different tool or snapshot context." };
    }
    return { result };
  } catch {
    return { error: "The local research service is unavailable. Try again after it starts." };
  }
}
