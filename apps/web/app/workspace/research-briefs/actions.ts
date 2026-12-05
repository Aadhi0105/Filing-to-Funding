"use server";

import { headers } from "next/headers";
import { analystSession, workspaceEnabled, workspaceSameOrigin } from "../../analyst-auth";
import type { components } from "../../api-types";
import { localResearchOrigin } from "../research-data";

type Models = components["schemas"];
export type Brief = Models["ResearchBrief"];

export async function buildResearchBrief(form: FormData): Promise<{ brief?: Brief; error?: string }> {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request) ||
      !workspaceSameOrigin(request) || !await analystSession(request)) {
    return { error: "Sign in to the local workspace to build a brief." };
  }
  const read = (name: string) => String(form.get(name) ?? "").trim();
  const version = read("dataset_version");
  const snapshot = read("snapshot_id");
  const filedBy = read("filed_by");
  const compareTo = read("compare_to");
  const companies = form.getAll("company").map(String);
  if (!/^v[0-9]{4,8}$/.test(version) || !/^[a-f0-9]{64}$/.test(snapshot) ||
      [filedBy, compareTo].some((day) => day && !/^\d{4}-\d{2}-\d{2}$/.test(day))) {
    return { error: "Choose a published snapshot and valid filing cutoffs." };
  }
  if (companies.length < 2 || companies.length > 3 || companies.some((cik) => !/^\d{10}$/.test(cik))) {
    return { error: "Choose two or three issuers." };
  }
  const body: Models["BriefArguments"] = {
    companies,
    metric: read("metric") as Models["BriefArguments"]["metric"],
    duration: read("duration") as Models["BriefArguments"]["duration"],
    fiscal_year: read("fiscal_year") ? Number(read("fiscal_year")) : null,
    quarter: read("quarter") ? Number(read("quarter")) : null,
    compare_to: compareTo || null,
    use_model: process.env.FILING_BRIEF_MODEL_ENABLED === "1" && read("use_model") === "on",
  };

  try {
    const url = new URL("/internal/research-briefs", localResearchOrigin());
    url.search = new URLSearchParams({
      dataset_version: version, snapshot_id: snapshot, ...(filedBy ? { filed_by: filedBy } : {}),
    }).toString();
    const response = await fetch(url, {
      method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" },
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(12_000),
    });
    const data = await response.json();
    if (!response.ok) {
      return { error: typeof data?.detail === "string" ? data.detail : "Check the issuer, metric, and fiscal period selections." };
    }
    const brief: Brief = data;
    if (brief.contract_version !== "g10.2" || brief.context.dataset_version !== version ||
        brief.snapshot_id !== snapshot || brief.context.filed_by !== (filedBy || null) ||
        brief.compare_to !== (compareTo || null) || brief.metric !== body.metric ||
        brief.rows.map((row) => row.cik).join(",") !== companies.join(",")) {
      return { error: "The brief did not match the selected research context." };
    }
    return { brief };
  } catch {
    return { error: "The local research service is unavailable." };
  }
}
