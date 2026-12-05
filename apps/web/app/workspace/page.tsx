import Link from "next/link";
import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { analystSession, workspaceEnabled } from "../analyst-auth";
import { Workspace } from "../workspace";
import { AnalystResearch } from "./analyst-research";
import { personalWorkspace } from "./personal-workspace";
import { WorkspaceSettings, WorkspaceSignIn } from "./workspace-forms";

export const metadata: Metadata = { title: "Private Workspace | Filing-to-Funding", robots: "noindex, nofollow" };
export const dynamic = "force-dynamic";

type Search = Record<string, string | string[] | undefined>;

export default async function AnalystWorkspacePage({ searchParams }: { searchParams: Promise<Search> }) {
  const requestHeaders = await headers();
  if (!workspaceEnabled(requestHeaders)) notFound();

  const session = await analystSession(requestHeaders);
  const name = session ? await personalWorkspace(session.user.id) : undefined;

  return (
    <Workspace route="/workspace">
      <div className="page-heading">
        <div>
          <h1>Private Workspace</h1>
          <p>Your personal space for Filing-to-Funding research.</p>
        </div>
      </div>
      {session && name ? <>
        <WorkspaceSettings name={name} email={session.user.email} />
        <div className="analyst-item-actions research-section">
          <Link href="/workspace/funding">Saved funding scenarios</Link>
          <Link href="/workspace/alerts">Research alerts</Link>
          {process.env.FILING_RESEARCH_TOOLS === "1" && <>
            <Link href="/workspace/research-tools">Research tools</Link>
            <Link href="/workspace/research-briefs">Research briefs</Link>
          </>}
        </div>
        <AnalystResearch owner={session.user.id} selection={await searchParams} />
      </> : <WorkspaceSignIn />}
    </Workspace>
  );
}
