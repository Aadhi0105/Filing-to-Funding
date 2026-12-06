"use server";

import { headers } from "next/headers";
import { analystSession, workspaceEnabled, workspaceSameOrigin } from "../../analyst-auth";
import { submitTool } from "../../research-request";
import { localResearchOrigin } from "../research-data";

export async function runResearch(form: FormData) {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request) ||
      !workspaceSameOrigin(request) || !await analystSession(request)) {
    return { error: "Sign in to the local analyst workspace to run research tools." };
  }

  return submitTool(form, new URL("/internal/research-tools", localResearchOrigin()).href);
}
