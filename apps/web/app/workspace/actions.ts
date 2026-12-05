"use server";

import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { analystSession, workspaceSameOrigin } from "../analyst-auth";
import { renamePersonalWorkspace } from "./personal-workspace";

export type RenameState = { name?: string; error?: string };

export async function renameWorkspace(_: RenameState, form: FormData): Promise<RenameState> {
  const requestHeaders = await headers();
  if (!workspaceSameOrigin(requestHeaders)) return { error: "The request could not be verified." };

  const session = await analystSession(requestHeaders);
  if (!session) return { error: "Your session has ended. Reload the page to sign in again." };

  const input = form.get("name");
  const name = typeof input === "string" ? input.trim() : "";
  if (!name || name.length > 80 || /[\u0000-\u001f\u007f]/.test(name)) {
    return { error: "Enter a workspace name with 1 to 80 characters." };
  }
  try {
    const savedName = await renamePersonalWorkspace(session.user.id, name);
    revalidatePath("/workspace");
    return { name: savedName };
  } catch {
    return { error: "The workspace could not be saved. Try again." };
  }
}
