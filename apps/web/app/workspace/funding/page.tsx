import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { analystSession, hostedAnalystPilot, workspaceEnabled } from "../../analyst-auth";
import { FundingResult, ResearchWorkspace } from "../../research-workspace";
import { Workspace } from "../../workspace";
import { RemoveFundingForm } from "../funding-forms";
import { fundingList, getFunding } from "../funding-store";
import { workspaceUuid } from "../mutation-auth";
import { workspaceResearchEnabled } from "../research-access";

export const metadata = { title: "Saved Funding Scenarios | Filing-to-Funding", robots: "noindex, nofollow" };
export const dynamic = "force-dynamic";

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });

export default async function WorkspaceFunding({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const request = await headers();
  if (!workspaceEnabled(request) || !workspaceResearchEnabled()) notFound();
  const hosted = hostedAnalystPilot();
  const session = await analystSession(request);
  if (!session) redirect("/workspace");

  const { saved } = await searchParams;
  const owner = session.user.id;
  if (saved !== undefined) {
    const item = typeof saved === "string" && workspaceUuid.test(saved) ? await getFunding(owner, saved) : null;
    return <Workspace route="/workspace" hostedAnalyst={hosted}>
      <Link className="text-button" href="/workspace/funding">Back to saved funding scenarios</Link>
      {item ? <>
        <div className="page-heading analyst-replay" id="saved-scenario">
          <div><h1>{item.name}</h1><p>Saved calculation · Dataset {item.result.context.dataset_version} · SEC cutoff {item.result.context.filing_cutoff}</p></div>
        </div>
        <FundingResult scenario={item.result} snapshotId={item.snapshot_id} savedInputs={item.request} />
        <div className="analyst-replay"><RemoveFundingForm id={item.id} /></div>
      </> : <p className="panel notice" role="status">This saved scenario is unavailable.</p>}
    </Workspace>;
  }

  const savedItems = await fundingList(owner);
  return <ResearchWorkspace page="funding" privateFunding hostedAnalyst={hosted}>
    <Link className="text-button" href="/workspace">Back to private workspace</Link>
    <section className="panel analyst-research-card research-section" aria-label="Saved funding scenarios">
      <header className="analyst-section-heading"><div><h2>Saved funding scenarios</h2><p>Reopen or export a calculation with its original assumptions.</p></div></header>
      {savedItems.length ? <ul className="analyst-saved-list">{savedItems.map((item) => <li key={item.id}>
        <h3><Link href={`/workspace/funding?saved=${item.id}#saved-scenario`}>{item.name}</Link></h3>
        <p>{item.dataset_version} · {usd.format(Number(item.incremental_interest_usd))} incremental interest</p>
      </li>)}</ul> : <p className="analyst-empty">Calculate a scenario below to save it here.</p>}
    </section>
  </ResearchWorkspace>;
}
