"use client";

import { UsOnlyNote, Workspace } from "./workspace";
import { polishedLayoutEnabled } from "./feature-flags";
import type { components } from "./api-types";
import { useResource } from "./research-workspace";
import { submitBrief, submitTool } from "./research-request";
import { ToolConsole } from "./workspace/research-tools/tool-console";
import { BriefBuilder } from "./workspace/research-briefs/brief-builder";

type Model = components["schemas"];
const runToolAction = (form: FormData) => submitTool(form, "/api/v1/research-tools");
const runBriefAction = (form: FormData) => submitBrief(form, "/api/v1/research-briefs", false);

export function PublicResearch({ view }: { view: "tools" | "briefs" }) {
  const catalog = useResource<Model["DatasetList"]>("/datasets");
  const issuers = useResource<Model["CompanyList"]>("/companies");
  const brief = view === "briefs";
  return <Workspace route={brief ? "/research-briefs" : "/research-tools"}
    version={catalog.value?.active_version} catalog={catalog.value}>
    <header className="page-heading"><div>
      <h1>{brief ? (polishedLayoutEnabled ? "Research Briefs" : "Research briefs") : polishedLayoutEnabled ? "Research Tools" : "Research tools"}</h1>
      <p>{brief
        ? "Compare a financial metric across two or three companies and trace the figures to SEC filings."
        : "Search SEC filings, inspect a financial metric, or run a funding scenario against a published snapshot."}</p>
    </div></header>
    <UsOnlyNote />
    {catalog.error || issuers.error
      ? <p className="panel notice error" role="alert">{catalog.error || issuers.error}</p>
      : catalog.value && issuers.value
        ? brief
          ? <BriefBuilder catalog={catalog.value} companies={issuers.value.companies} modelOptIn={false} runBriefAction={runBriefAction} />
          : <ToolConsole catalog={catalog.value} companies={issuers.value.companies} runToolAction={runToolAction} />
        : <p className="panel notice" role="status">Loading published research data…</p>}
  </Workspace>;
}
