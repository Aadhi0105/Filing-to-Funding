import Link from "next/link";
import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { analystSession, hostedAnalystPilot, workspaceEnabled } from "../analyst-auth";
import { Workspace } from "../workspace";
import { AnalystResearch } from "./analyst-research";
import { personalWorkspace } from "./personal-workspace";
import { hostedWorkspaceAlertsEnabled, hostedWorkspaceResearchEnabled } from "./research-access";
import { HostedWorkspaceSignIn, WorkspaceSettings, WorkspaceSignIn } from "./workspace-forms";

export const metadata: Metadata = { title: "Private Workspace | Filing-to-Funding", robots: "noindex, nofollow" };
export const dynamic = "force-dynamic";

type Search = Record<string, string | string[] | undefined>;

export default async function AnalystWorkspacePage({ searchParams }: { searchParams: Promise<Search> }) {
  const requestHeaders = await headers();
  if (!workspaceEnabled(requestHeaders)) notFound();

  const session = await analystSession(requestHeaders);
  const hosted = hostedAnalystPilot();
  const name = session ? await personalWorkspace(session.user.id) : undefined;

  if (hosted) {
    return (
      <Workspace route="/workspace" hostedAnalyst>
        <div className="page-heading">
          <div>
            <h1>Private Workspace</h1>
            <p>Your personal space for the Filing-to-Funding analyst pilot.</p>
          </div>
        </div>
        {session && name
          ? <>
              <WorkspaceSettings name={name} email={session.user.email} />
              {hostedWorkspaceResearchEnabled() && <>
                <div className="analyst-item-actions research-section">
                  <Link href="/workspace/funding">Saved funding scenarios</Link>
                  {hostedWorkspaceAlertsEnabled() && <Link href="/workspace/alerts" prefetch={false}>Research alerts</Link>}
                </div>
                <AnalystResearch owner={session.user.id} selection={await searchParams} hosted />
              </>}
            </>
          : <HostedWorkspaceSignIn denied={(await searchParams)["sign-in"] === "failed"} />}
      </Workspace>
    );
  }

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
          <Link href="/workspace/alerts" prefetch={false}>Research alerts</Link>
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
