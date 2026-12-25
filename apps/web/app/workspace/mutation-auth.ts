import "server-only";

import { headers } from "next/headers";
import { analystSession, workspaceSameOrigin } from "../analyst-auth";
import { ResearchUnavailable } from "./research-data";
import { workspaceAlertsEnabled, workspaceResearchEnabled } from "./research-access";

export const workspaceUuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;

export async function mutationOwner(scope: "research" | "alerts") {
  const enabled = scope === "alerts" ? workspaceAlertsEnabled() : workspaceResearchEnabled();
  if (!enabled) {
    throw new ResearchUnavailable("This workspace feature is unavailable.");
  }
  const request = await headers();
  if (!workspaceSameOrigin(request)) throw new ResearchUnavailable("The request could not be verified.");
  const session = await analystSession(request);
  if (!session) throw new ResearchUnavailable("Your session has ended. Sign in again.");
  return session.user.id;
}

export function labelFrom(form: FormData) {
  const name = String(form.get("name") ?? "").trim();
  if (!name || name.length > 80 || /[\u0000-\u001f\u007f]/.test(name)) {
    throw new ResearchUnavailable("Enter a name with 1 to 80 characters.");
  }
  return name;
}
