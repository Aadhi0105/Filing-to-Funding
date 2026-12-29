import type { components } from "./api-types";
import { dateLabel, displayValue, labelFor } from "./metric-format";

type Model = components["schemas"];
type Fact = Model["Analysis"]["sources"][number];
type Duration = Model["Analysis"]["duration"];
/** Signed terms that add up to one input. The label says what each filed amount covers. */
type Term = { amount: number; covers: string };
type Input = { concept: string; terms: Term[]; total: number };

const day = 86_400_000;
const time = (value: string) => Date.parse(`${value}T00:00:00Z`);
const days = (fact: Fact) => fact.period_start ? Math.round((time(fact.period_end) - time(fact.period_start)) / day) + 1 : 0;
const covers = (fact: Fact) => fact.period_start
  ? `${Math.round(days(fact) / 30.44)} months to ${dateLabel(fact.period_end)}` : dateLabel(fact.period_end);

/** Amounts in USD millions without rounding, so the shown steps add up exactly. */
const millions = new Intl.NumberFormat("en-US", { maximumFractionDigits: 6 });
const money = (value: number) => `${value < 0 ? "−" : ""}$${millions.format(Math.abs(value) / 1e6)}M`;

const formulas: Record<string, { inputs: string[]; combine: (...values: number[]) => number; write: (...values: string[]) => string }> = {
  operating_cash_flow: { inputs: ["operating_cash_flow"], combine: (cash) => cash, write: (cash) => cash },
  cash_capex: { inputs: ["cash_capex_outflow"], combine: (capex) => capex, write: (capex) => capex },
  free_cash_flow: { inputs: ["operating_cash_flow", "cash_capex_outflow"],
    combine: (cash, capex) => cash - capex, write: (cash, capex) => `${cash} − ${capex}` },
  fcf_margin: { inputs: ["operating_cash_flow", "cash_capex_outflow", "revenue"],
    combine: (cash, capex, revenue) => (cash - capex) / revenue, write: (cash, capex, revenue) => `(${cash} − ${capex}) ÷ ${revenue}` },
  cash_conversion: { inputs: ["operating_cash_flow", "net_income"],
    combine: (cash, income) => cash / income, write: (cash, income) => `${cash} ÷ ${income}` },
  working_capital: { inputs: ["current_assets", "current_liabilities"],
    combine: (assets, liabilities) => assets - liabilities, write: (assets, liabilities) => `${assets} − ${liabilities}` },
  current_ratio: { inputs: ["current_assets", "current_liabilities"],
    combine: (assets, liabilities) => assets / liabilities, write: (assets, liabilities) => `${assets} ÷ ${liabilities}` },
  cash_ratio: { inputs: ["cash_and_equivalents", "current_liabilities"],
    combine: (cash, liabilities) => cash / liabilities, write: (cash, liabilities) => `${cash} ÷ ${liabilities}` },
};

function input(concept: string, facts: Fact[], duration: Duration, end: string): Input | null {
  // Capital expenditure is filed as an outflow and published as a positive amount.
  const sign = concept === "cash_capex_outflow" ? -1 : 1;
  const matching = facts.filter((fact) => fact.concept === concept && fact.unit === "USD");
  // Two different amounts for the same dates need the filings themselves, not a calculation.
  if (new Set(matching.map((fact) => `${fact.period_start}|${fact.period_end}`)).size !== matching.length) return null;
  const build = (parts: [Fact, number][]): Input | null => {
    const terms = parts.map(([fact, direction]) => ({ amount: direction * sign * Number(fact.value), covers: covers(fact) }));
    return terms.every(({ amount }) => Number.isSafeInteger(amount))
      ? { concept, terms, total: terms.reduce((sum, { amount }) => sum + amount, 0) } : null;
  };
  // The longest window ending on the period end is the year-to-date or full-year amount.
  const current = matching.filter((fact) => fact.period_end === end).sort((a, b) => days(b) - days(a))[0];
  if (!current) return null;
  const start = current.period_start;
  if (!start || duration === "annual" || (duration === "quarter" && days(current) < 100) || (duration === "ttm" && days(current) > 350)) {
    return build([[current, 1]]);
  }
  if (duration === "quarter") {
    const earlier = matching.filter((fact) => fact.period_start === start && fact.period_end < end)
      .sort((a, b) => b.period_end.localeCompare(a.period_end))[0];
    return earlier ? build([[current, 1], [earlier, -1]]) : null;
  }
  const year = matching.find((fact) => days(fact) > 350 && time(fact.period_end) === time(start) - day);
  const prior = year && matching.find((fact) => fact.period_start === year.period_start && fact !== year &&
    Math.abs(days(fact) - days(current)) <= 8);
  return year && prior ? build([[year, 1], [current, 1], [prior, -1]]) : null;
}

/** Explains how the listed filings give the published value. Returns nothing unless the steps reproduce it. */
export function calculationSteps({ metric, value, unit, facts, duration, periodEnd }: {
  metric: string; value: string | null | undefined; unit: string; facts: Fact[]; duration: Duration; periodEnd: string;
}): { label: string; text: string }[] {
  const formula = formulas[metric];
  if (!formula || value == null) return [];
  const inputs = formula.inputs.map((concept) => input(concept, facts, duration, periodEnd));
  if (!inputs.every((entry) => entry !== null)) return [];
  const result = formula.combine(...inputs.map(({ total }) => total));
  const published = Number(value);
  if (!Number.isFinite(result) || Math.abs(result - published) > (unit === "USD" ? 0 : Math.abs(published) * 1e-9)) return [];
  const steps = inputs.filter(({ terms }) => terms.length > 1).map(({ concept, terms, total }) => ({
    label: labelFor(concept === "cash_capex_outflow" ? "cash_capex" : concept),
    text: terms.map(({ amount, covers: window }, index) =>
      `${index ? (amount < 0 ? " − " : " + ") : amount < 0 ? "−" : ""}${money(Math.abs(amount))} (${window})`).join("") + ` = ${money(total)}`,
  }));
  if (inputs.length > 1) {
    const shown = inputs.map(({ total }) => total < 0 ? `(${money(total)})` : money(total));
    steps.push({ label: labelFor(metric), text: `${formula.write(...shown)} = ${unit === "USD" ? money(result) : displayValue(value, unit)}` });
  }
  return steps;
}
