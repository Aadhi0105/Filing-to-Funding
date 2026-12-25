import type { components } from "../api-types";

const version = /^v[0-9]{4,8}$/;
const date = /^\d{4}-\d{2}-\d{2}$/;
const decimal = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;
const fields = new Set([
  "principal_usd", "maturity_source", "repricing_share", "shock_bps", "horizon_years",
  "spread_bps", "maturity", "curve_date",
]);
const maturities = new Set(["two_year", "five_year", "ten_year"]);

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function decimalText(value: unknown) {
  return typeof value === "string" && value.length <= 128 && decimal.test(value);
}

function publishedMaturity(value: unknown, dataset: string) {
  return record(value) && Object.keys(value).length === 4 &&
    typeof value.cik === "string" && /^[0-9]{10}$/.test(value.cik) &&
    typeof value.accession === "string" && /^\d{10}-\d{2}-\d{6}$/.test(value.accession) &&
    typeof value.fiscal_year === "number" && Number.isInteger(value.fiscal_year) &&
    value.fiscal_year >= 1900 && value.fiscal_year <= 9999 && value.dataset_version === dataset;
}

export function isPublishedVersion(value: string) {
  return version.test(value);
}

export function isPublishedDate(value: string) {
  return date.test(value);
}

export function pilotFundingInput(
  value: unknown, dataset: string,
): value is components["schemas"]["ScenarioInputs"] {
  if (!record(value) || Object.keys(value).some((field) => !fields.has(field))) return false;
  const { principal_usd, maturity_source, repricing_share, shock_bps, horizon_years, spread_bps, maturity, curve_date } = value;
  return (maturity_source == null
    ? decimalText(principal_usd)
    : principal_usd == null && publishedMaturity(maturity_source, dataset)) &&
    [repricing_share, shock_bps, horizon_years].every(decimalText) &&
    (spread_bps == null || decimalText(spread_bps)) &&
    typeof maturity === "string" && maturities.has(maturity) &&
    (curve_date == null || (typeof curve_date === "string" && isPublishedDate(curve_date)));
}
