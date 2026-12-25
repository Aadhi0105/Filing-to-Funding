import { expect, test } from "@playwright/test";
import { pilotFundingInput } from "../app/workspace/funding-input";

const dataset = "v0004";
const inputs = {
  principal_usd: "150000000",
  repricing_share: "0.30",
  shock_bps: "100",
  horizon_years: "1",
  maturity: "five_year",
};

test("hosted funding forwards only valid calculation fields", () => {
  expect(pilotFundingInput(inputs, dataset)).toBe(true);
  expect(pilotFundingInput({ ...inputs, workspace_name: "Private label" }, dataset)).toBe(false);
  expect(pilotFundingInput({ ...inputs, principal_usd: "analyst@example.test" }, dataset)).toBe(false);
  expect(pilotFundingInput({ ...inputs, curve_date: "unrelated query" }, dataset)).toBe(false);
});

test("hosted calculation accepts a filing reference pinned to the selected snapshot", () => {
  const debt = {
    ...inputs,
    principal_usd: null,
    maturity_source: {
      cik: "0000049826",
      accession: "0000049826-26-000001",
      fiscal_year: 2027,
      dataset_version: dataset,
    },
  };
  expect(pilotFundingInput(debt, dataset)).toBe(true);
  expect(pilotFundingInput(debt, "v0006")).toBe(false);
  expect(pilotFundingInput({ ...debt, principal_usd: "150000000" }, dataset)).toBe(false);
  expect(pilotFundingInput({
    ...debt,
    maturity_source: { ...debt.maturity_source, private_record_id: "fixture" },
  }, dataset)).toBe(false);
});
