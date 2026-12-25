import "server-only";

import type { components } from "../api-types";
import type { PeerMetric, PeerDuration } from "../peer-settings";
import { hostedAnalystPilot } from "../analyst-auth";
import { hostedWorkspaceAlertsEnabled, hostedWorkspaceResearchEnabled } from "./research-access";

type Model = components["schemas"];
export type PeerResult = Model["PeerComparison"];
export type Company = Model["Company"];

export class ResearchUnavailable extends Error {}

export function localResearchOrigin() {
  const origin = new URL(process.env.FILING_API_ORIGIN || "http://127.0.0.1:8000");
  if (origin.protocol !== "http:" || !["localhost", "127.0.0.1"].includes(origin.hostname) ||
      origin.username || origin.password || origin.pathname !== "/" || origin.search || origin.hash) {
    throw new ResearchUnavailable("Configure the loopback research service for this workspace.");
  }
  return origin;
}

export type WorkspaceResearchPath = "datasets" | "companies" | "peers" | "funding/curve" |
  "funding/scenario" | "change-events" | `companies/${string}/debt-notes`;

const metadataIdentity = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity";
let cachedIdentity: { audience: string; token: string; expiresAt: number } | undefined;
let pendingIdentity: Promise<string> | undefined;

async function requestIdentity(audience: string) {
  const url = new URL(metadataIdentity);
  url.searchParams.set("audience", audience);
  const response = await fetch(url, {
    headers: { "Metadata-Flavor": "Google" }, cache: "no-store", redirect: "error",
    signal: AbortSignal.timeout(2000),
  });
  if (!response.ok) throw new ResearchUnavailable("Research service identity is unavailable.");
  const token = (await response.text()).trim();
  if (!/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) throw new ResearchUnavailable("Research service identity is unavailable.");
  cachedIdentity = { audience, token, expiresAt: Date.now() + 5 * 60 * 1000 };
  return token;
}

function researchIdentity(audience: string) {
  if (cachedIdentity?.audience === audience && cachedIdentity.expiresAt > Date.now()) {
    return Promise.resolve(cachedIdentity.token);
  }
  pendingIdentity ??= requestIdentity(audience).finally(() => { pendingIdentity = undefined; });
  return pendingIdentity;
}

export async function fetchWorkspaceResearch(
  path: WorkspaceResearchPath,
  parameters?: URLSearchParams,
  body?: Model["ScenarioInputs"],
): Promise<Response> {
  const headers = new Headers();
  let origin: URL;
  if (hostedAnalystPilot()) {
    const configured = process.env.FILING_ANALYST_RESEARCH_ORIGIN ?? "";
    if (!hostedWorkspaceResearchEnabled() || (path === "change-events" && !hostedWorkspaceAlertsEnabled()) ||
        !/^https:\/\/[a-z0-9.-]+\.run\.app\/?$/.test(configured)) {
      throw new ResearchUnavailable("The hosted research service is unavailable.");
    }
    origin = new URL(configured);
    headers.set("Authorization", "Bearer " + await researchIdentity(origin.origin));
  } else {
    origin = localResearchOrigin();
  }
  const url = new URL(`/api/v1/${path}`, origin);
  if (parameters) url.search = parameters.toString();
  if (body) headers.set("Content-Type", "application/json");

  return fetch(url, {
    headers, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10_000),
    ...(body ? { method: "POST", body: JSON.stringify(body) } : {}),
  });
}

async function readResearch<T>(path: WorkspaceResearchPath, parameters?: URLSearchParams, body?: Model["ScenarioInputs"]): Promise<T> {
  const response = await fetchWorkspaceResearch(path, parameters, body).catch(() => null);
  if (!response?.ok) {
    if (body && (response?.status === 422 || response?.status === 409)) {
      const error = await response.json().catch(() => null);
      throw new ResearchUnavailable(typeof error?.detail === "string" ? error.detail : "Check the scenario assumptions.");
    }
    if (response?.status === 422) {
      throw new ResearchUnavailable("Check that the selected issuers and period are covered by this snapshot.");
    }
    throw new ResearchUnavailable("The requested research data is unavailable. Try again shortly.");
  }
  return response.json();
}

export function datasetCatalog() {
  return readResearch<Model["DatasetList"]>("datasets");
}

export function companyCatalog() {
  return readResearch<Model["CompanyList"]>("companies");
}

export type ComparisonSelection = {
  ciks: string[];
  dataset_version: string;
  duration: PeerDuration;
  metric: PeerMetric;
  period_end?: string;
};

export async function comparePeers(selection: ComparisonSelection) {
  const params = new URLSearchParams({
    mode: "platform_snapshot",
    dataset_version: selection.dataset_version,
    expected_dataset_version: selection.dataset_version,
    duration: selection.duration,
    metric: selection.metric,
  });
  if (selection.period_end) params.set("period_end", selection.period_end);
  for (const cik of selection.ciks) params.append("company", cik);
  const result = await readResearch<PeerResult>("peers", params);
  const actual = new Set(result.rows.map(({ company }) => company.cik));
  if (result.context.mode !== "platform_snapshot" ||
      result.context.dataset_version !== selection.dataset_version ||
      result.duration !== selection.duration || result.metric !== selection.metric ||
      (selection.period_end && selection.period_end !== result.period_end) ||
      actual.size !== selection.ciks.length || selection.ciks.some((cik) => !actual.has(cik))) {
    throw new ResearchUnavailable("The comparison did not match the selected issuers or snapshot.");
  }
  return result;
}

export function calculatePinnedFunding(dataset: string, body: Model["ScenarioInputs"]) {
  const params = new URLSearchParams({
    mode: "platform_snapshot", dataset_version: dataset, expected_dataset_version: dataset,
  });
  return readResearch<Model["Scenario"]>("funding/scenario", params, body);
}

export function publishedChanges(fromVersion: string, toVersion: string) {
  return readResearch<Model["PublishedChanges"]>("change-events", new URLSearchParams({
    from_version: fromVersion, to_version: toVersion,
  }));
}
