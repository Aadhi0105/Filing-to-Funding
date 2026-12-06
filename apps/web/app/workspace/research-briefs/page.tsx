import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { analystSession, workspaceEnabled } from "../../analyst-auth";
import { Workspace } from "../../workspace";
import { companyCatalog, datasetCatalog } from "../research-data";
import { buildResearchBrief } from "./actions";
import { BriefBuilder } from "./brief-builder";

export const dynamic = "force-dynamic";
export const metadata = { title: "Research Briefs | Filing-to-Funding", robots: "noindex, nofollow" };

export default async function ResearchBriefsPage() {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request)) notFound();
  if (!await analystSession(request)) redirect("/workspace");

  const [catalog, issuers] = await Promise.all([
    datasetCatalog().catch(() => null), companyCatalog().catch(() => null),
  ]);
  return <Workspace route="/workspace">
    <header className="page-heading">
      <div><h1>Research briefs</h1><p>Review a financial metric across two or three companies and trace the figures back to their filings.</p></div>
      <Link href="/workspace/research-tools" className="text-button">Research tools</Link>
    </header>
    {catalog && issuers ? <BriefBuilder catalog={catalog} companies={issuers.companies}
      modelOptIn={process.env.FILING_BRIEF_MODEL_ENABLED === "1"} runBriefAction={buildResearchBrief} />
      : <p className="panel notice error" role="alert">The local research service is unavailable.</p>}
  </Workspace>;
}
