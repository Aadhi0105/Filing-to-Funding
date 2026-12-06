"use server";

import { headers } from "next/headers";
import { analystSession, workspaceEnabled, workspaceSameOrigin } from "../../analyst-auth";
import { submitBrief } from "../../research-request";
import { localResearchOrigin } from "../research-data";

export async function buildResearchBrief(form: FormData) {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request) ||
      !workspaceSameOrigin(request) || !await analystSession(request)) {
    return { error: "Sign in to the local workspace to build a brief." };
  }
  return submitBrief(form, new URL("/internal/research-briefs", localResearchOrigin()).href, process.env.FILING_BRIEF_MODEL_ENABLED === "1");
}
