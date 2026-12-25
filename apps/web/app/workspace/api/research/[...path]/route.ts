import type { components } from "../../../../api-types";
import { analystSession, workspaceEnabled, workspaceSameOrigin } from "../../../../analyst-auth";
import { readBoundedBody } from "../../../../request-body";
import { isPublishedDate, isPublishedVersion, pilotFundingInput } from "../../../funding-input";
import { hostedWorkspaceResearchEnabled } from "../../../research-access";
import { fetchWorkspaceResearch, type WorkspaceResearchPath } from "../../../research-data";

const headers = { "Cache-Control": "private, no-store", "Content-Type": "application/json" };
const debtNotes = /^companies\/[0-9]{10}\/debt-notes$/;
const snapshotKeys = new Set(["mode", "dataset_version", "expected_dataset_version"]);

type Route = { params: Promise<{ path: string[] }> };

function response(detail: string, status: number) {
  return Response.json({ detail }, { status, headers });
}

function snapshotQuery(url: URL, path: string) {
  const query = url.searchParams;
  const version = query.get("dataset_version") ?? "";
  const curveDate = query.get("curve_date");
  if (path === "datasets") return query.size === 0;
  return isPublishedVersion(version) && query.get("mode") === "platform_snapshot" &&
    query.get("expected_dataset_version") === version &&
    query.size === new Set(query.keys()).size &&
    [...query.keys()].every((key) => snapshotKeys.has(key) || (path === "funding/curve" && key === "curve_date")) &&
    (curveDate === null || isPublishedDate(curveDate));
}

async function serve(request: Request, { params }: Route) {
  const path = (await params).path.join("/");
  const isPost = request.method === "POST";
  const allowed = isPost ? path === "funding/scenario"
    : path === "datasets" || path === "funding/curve" || debtNotes.test(path);
  if (!hostedWorkspaceResearchEnabled() || !workspaceEnabled(request.headers) || !allowed) {
    return response("Unknown workspace research route.", 404);
  }
  if (isPost && !workspaceSameOrigin(request.headers)) return response("The request could not be verified.", 403);
  if (!await analystSession(request.headers)) return response("Sign in to your private workspace.", 401);

  const url = new URL(request.url);
  if (url.search.length > 256 || !snapshotQuery(url, path)) return response("Choose a published dataset and valid date.", 422);

  let inputs: components["schemas"]["ScenarioInputs"] | undefined;
  if (isPost) {
    const type = request.headers.get("content-type")?.split(";", 1)[0].trim().toLowerCase();
    const encoding = request.headers.get("content-encoding");
    if (type !== "application/json" || (encoding && encoding !== "identity")) {
      return response("Use uncompressed application/json.", 415);
    }
    const bytes = await readBoundedBody(request, 2048);
    if (!bytes) return response("The scenario input is too large.", 413);
    let parsed: unknown;
    try {
      parsed = JSON.parse(new TextDecoder().decode(bytes));
    } catch {
      return response("Enter valid scenario inputs.", 422);
    }
    if (!pilotFundingInput(parsed, url.searchParams.get("dataset_version") ?? "")) {
      return response("Enter valid scenario inputs for the selected dataset.", 422);
    }
    inputs = parsed;
  }

  try {
    const upstream = await fetchWorkspaceResearch(path as WorkspaceResearchPath, url.searchParams, inputs);
    if (upstream.ok) return new Response(upstream.body, { status: 200, headers });
    if (upstream.status === 422 || upstream.status === 409) {
      return response("Check the funding assumptions and dataset selection.", upstream.status);
    }
    if (upstream.status === 404) return response("The requested publication is unavailable.", 404);
    return response("The research service is temporarily unavailable.", 503);
  } catch {
    return response("The research service is temporarily unavailable.", 503);
  }
}

export const GET = serve;
export const POST = serve;
