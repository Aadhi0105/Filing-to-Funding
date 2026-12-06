import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { analystSession, workspaceEnabled } from "../../analyst-auth";
import { Workspace } from "../../workspace";
import { companyCatalog, datasetCatalog } from "../research-data";
import { runResearch } from "./actions";
import { ToolConsole } from "./tool-console";

export const dynamic = "force-dynamic";
export const metadata = { title: "Research Tools | Filing-to-Funding", robots: "noindex, nofollow" };

export default async function ResearchToolsPage() {
  const request = await headers();
  if (process.env.FILING_RESEARCH_TOOLS !== "1" || !workspaceEnabled(request)) notFound();
  if (!await analystSession(request)) redirect("/workspace");

  const [catalog, issuers] = await Promise.all([
    datasetCatalog().catch(() => null), companyCatalog().catch(() => null),
  ]);
  return <Workspace route="/workspace">
    <header className="page-heading">
      <div><h1>Research tools</h1><p>Search filings, check a financial metric, or calculate a funding scenario against a published snapshot.</p></div>
      <Link href="/workspace" className="text-button">Back to private workspace</Link>
    </header>
    {catalog && issuers ? <ToolConsole catalog={catalog} companies={issuers.companies} runToolAction={runResearch} />
      : <p className="panel notice error" role="alert">The local research service is unavailable.</p>}
  </Workspace>;
}
