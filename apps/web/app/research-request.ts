import type { components } from "./api-types";

type Models = components["schemas"];
export type ResearchResult = Models["SearchFilingsResponse"] | Models["GetMetricResponse"] | Models["CalculateFundingResponse"];
export type ResearchTool = ResearchResult["tool"];

const field = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

// The API needs both parts of an explicit quarterly or trailing period, and only the year of an annual one.
function periodError(duration: string, year: string, quarter: string) {
  if (duration === "annual") return quarter ? "Clear the fiscal quarter for a fiscal-year view." : null;
  if (year && !quarter) return "Choose a fiscal quarter for that year, or clear the year to use the latest period.";
  if (quarter && !year) return "Enter a fiscal year for that quarter, or choose the latest period.";
  return null;
}

export type Brief = Models["ResearchBrief"];
export type ToolOutcome = { result?: ResearchResult; error?: string };
export type BriefOutcome = { brief?: Brief; error?: string };

export async function submitTool(form: FormData, endpoint: string): Promise<ToolOutcome> {
  const version = field(form, "dataset_version");
  const snapshot = field(form, "snapshot_id");
  const cutoff = field(form, "filed_by");
  if (!/^v[0-9]{4,8}$/.test(version) || !/^[a-f0-9]{64}$/.test(snapshot) ||
      (cutoff && !/^\d{4}-\d{2}-\d{2}$/.test(cutoff))) {
    return { error: "Choose a published snapshot and a valid filing cutoff." };
  }
  const tool = field(form, "tool");
  const cik = field(form, "cik");
  const scenarios = ["principal_usd", "repricing_share", "shock_bps", "horizon_years", "maturity"] as const;
  const year = field(form, "fiscal_year");
  const quarter = field(form, "quarter");
  const topic = field(form, "topic");
  let args: Record<string, string | number | null>;

  const period = tool === "get_metric" ? periodError(field(form, "duration"), year, quarter) : null;
  if (period) return { error: period };

  switch (tool) {
    case "search_filings":
      args = { cik, topic, ...(topic === "periodic" ? { query: field(form, "query") || null, form: field(form, "filing_form") || null } : {}) };
      break;
    case "get_metric":
      args = { cik, metric: field(form, "metric"), duration: field(form, "duration"),
        fiscal_year: year ? Number(year) : null, quarter: quarter ? Number(quarter) : null };
      break;
    case "calculate_funding_scenario":
      args = Object.fromEntries(scenarios.map((name) => [name, field(form, name)]));
      args.spread_bps = field(form, "spread_bps") || null;
      args.curve_date = field(form, "curve_date") || null;
      break;
    default:
      return { error: "Choose one of the three approved research tools." };
  }

  const body = JSON.stringify({ tool, arguments: args });
  if (new TextEncoder().encode(body).length > 2048) return { error: "The tool inputs are too long." };
  try {
    const query = new URLSearchParams({
      dataset_version: version, snapshot_id: snapshot, ...(cutoff ? { filed_by: cutoff } : {}),
    }).toString();
    const response = await fetch(`${endpoint}?${query}`, {
      method: "POST", body, headers: { "Content-Type": "application/json" },
      redirect: "error", cache: "no-store", signal: AbortSignal.timeout(10_000),
    });
    const data = await response.json();
    if (!response.ok) {
      return { error: typeof data?.detail === "string" ? data.detail : "Check the inputs for the selected tool." };
    }
    const result: ResearchResult = data;
    if (result.tool !== tool || result.context.dataset_version !== version || result.snapshot_id !== snapshot ||
        result.context.filed_by !== (cutoff || null) || result.contract_version !== "g10.1") {
      return { error: "The research service returned a different tool or snapshot context." };
    }
    return { result };
  } catch {
    return { error: "The research service is unavailable. Try again shortly." };
  }
}

export async function submitBrief(form: FormData, endpoint: string, allowModel: boolean): Promise<BriefOutcome> {
  const read = (name: string) => String(form.get(name) ?? "").trim();
  const version = read("dataset_version");
  const snapshot = read("snapshot_id");
  const filedBy = read("filed_by");
  const compareTo = read("compare_to");
  const companies = form.getAll("company").map(String);
  if (!/^v[0-9]{4,8}$/.test(version) || !/^[a-f0-9]{64}$/.test(snapshot) ||
      [filedBy, compareTo].some((day) => day && !/^\d{4}-\d{2}-\d{2}$/.test(day))) {
    return { error: "Choose a published snapshot and valid filing cutoffs." };
  }
  if (companies.length < 2 || companies.length > 3 || companies.some((cik) => !/^\d{10}$/.test(cik))) {
    return { error: "Choose two or three issuers." };
  }
  const period = periodError(read("duration"), read("fiscal_year"), read("quarter"));
  if (period) return { error: period };
  const body: Models["BriefArguments"] = {
    companies,
    metric: read("metric") as Models["BriefArguments"]["metric"],
    duration: read("duration") as Models["BriefArguments"]["duration"],
    fiscal_year: read("fiscal_year") ? Number(read("fiscal_year")) : null,
    quarter: read("quarter") ? Number(read("quarter")) : null,
    compare_to: compareTo || null,
    use_model: allowModel && read("use_model") === "on",
  };

  try {
    const query = new URLSearchParams({
      dataset_version: version, snapshot_id: snapshot, ...(filedBy ? { filed_by: filedBy } : {}),
    }).toString();
    const response = await fetch(`${endpoint}?${query}`, {
      method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" },
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(12_000),
    });
    const data = await response.json();
    if (!response.ok) {
      return { error: typeof data?.detail === "string" ? data.detail : "Check the issuer, metric, and fiscal period selections." };
    }
    const brief: Brief = data;
    if (brief.contract_version !== "g10.2" || brief.context.dataset_version !== version ||
        brief.snapshot_id !== snapshot || brief.context.filed_by !== (filedBy || null) ||
        brief.compare_to !== (compareTo || null) || brief.metric !== body.metric ||
        brief.rows.map((row) => row.cik).join(",") !== companies.join(",")) {
      return { error: "The brief did not match the selected research context." };
    }
    return { brief };
  } catch {
    return { error: "The research service is unavailable. Try again shortly." };
  }
}
