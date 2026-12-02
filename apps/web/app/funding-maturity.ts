import type { components } from "./api-types";

type Models = components["schemas"];
type Reference = Models["MaturityReference"];
const keys = ["debt_cik", "debt_accession", "debt_year", "debt_version"] as const;

export function maturityFundingLink(cik: string, accession: string, fiscalYear: number, context: Models["Context"]) {
  const query = new URLSearchParams({
    debt_cik: cik, debt_accession: accession, debt_year: String(fiscalYear), debt_version: context.dataset_version,
  });
  if (context.mode === "filed_by" && context.filed_by) {
    query.set("mode", context.mode);
    query.set("filed_by", context.filed_by);
  }
  if (context.mode === "platform_snapshot") {
    query.set("mode", context.mode);
    query.set("dataset_version", context.dataset_version);
  }
  return `/funding?${query}`;
}

export function readMaturityLink(query: URLSearchParams) {
  if (!keys.some((key) => query.has(key))) return { active: false, reference: null };
  const [cik, accession, year, version] = keys.map((key) => query.get(key) ?? "");
  const reference: Reference | null = /^\d{10}$/.test(cik) && /^\d{10}-\d{2}-\d{6}$/.test(accession) &&
    /^\d{4}$/.test(year) && Number(year) >= 1900 && /^v\d{4,8}$/.test(version)
    ? { cik, accession, fiscal_year: Number(year), dataset_version: version }
    : null;
  return { active: true, reference };
}

export const clearMaturityParams = Object.fromEntries(keys.map((key) => [key, ""]));
