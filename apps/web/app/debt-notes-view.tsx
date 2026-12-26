"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ExternalLink } from "lucide-react";
import { Button } from "../components/ui/button";
import type { components } from "./api-types";
import { coverageEnd } from "./coverage";
import { maturityFundingLink } from "./funding-maturity";

type Model = components["schemas"];
type Context = Model["Context"];
type Note = Model["PublishedDebtNote"];
type Response = Model["DebtNotesResponse"];
type Load = { path: string; attempt: number; response?: Response; error?: string; staleCatalog?: boolean };

const DebtMaturityChart = dynamic(
  () => import("./debt-maturity-chart").then((module) => module.DebtMaturityChart),
  { ssr: false, loading: () => <div className="debt-chart" aria-hidden="true" /> },
);

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const day = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const month = new Intl.DateTimeFormat("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
const eastern = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "America/New_York" });

const scopes: Record<string, string> = {
  long_term_debt_principal: "Long-term debt principal",
  total_borrowings_principal: "Total borrowings principal",
  principal_including_amounts_due_to_banks: "Principal including amounts due to banks",
  named_long_term_debt_and_notes_payable: "Named long-term debt and notes payable",
};
const unavailable = {
  not_in_snapshot: "Debt notes were not published in this snapshot.",
  no_reviewed_note_by_cutoff: "No reviewed annual debt note is available by the selected cutoff.",
  reviewed_note_superseded: "An eligible amendment superseded this note. Its debt disclosures are awaiting review.",
};

function FilingLink({ url, children, label }: { url: string; children: ReactNode; label?: string }) {
  return <a className="debt-source" href={url} target="_blank" rel="noreferrer" aria-label={label}>
    {children}<ExternalLink aria-hidden="true" size={13} />
  </a>;
}

function AmountLink({ amount, label }: { amount: Model["Amount"]; label: string }) {
  return <FilingLink url={amount.url} label={`${label} filing source, ${dollars.format(amount.amount_usd)}`}>
    {dollars.format(amount.amount_usd)}
  </FilingLink>;
}

function MaturitySchedule({ response, note }: { response: Response; note: Note }) {
  const { maturities } = note;
  const eligible = new Set(response.scenario_eligible_years);
  const firstYear = Number(note.report_end.slice(0, 4)) + 1;
  const byYear = new Map(maturities.rows.map((row) => [row.fiscal_year, row]));
  const rows = maturities.coverage === "selected_instruments"
    ? Array.from({ length: 5 }, (_, index) => ({ year: firstYear + index, fact: byYear.get(firstYear + index) }))
    : maturities.rows.map((fact) => ({ year: fact.fiscal_year, fact }));
  const points = rows.map(({ year, fact }) => ({
    year, thereafter: fact?.thereafter ?? false, amount: fact?.amount_usd ?? null,
  }));
  const reconciliation = maturities.reconciliation;
  return <section className="panel debt-panel" aria-labelledby="maturity-heading">
    <div className="panel-heading">
      <div><h3 id="maturity-heading">Debt maturities</h3><p>{scopes[maturities.scope] ?? "Reported debt principal"} · USD millions</p></div>
    </div>
    {maturities.coverage === "first_five_years" && <p className="debt-note">
      The filing lists five annual buckets. Amounts after FY{rows.at(-1)?.year} were unquantified.{" "}
      {maturities.coverage_evidence && <FilingLink url={maturities.coverage_evidence.url}>Coverage in filing</FilingLink>}
    </p>}
    {maturities.coverage === "selected_instruments" && <p className="debt-note">
      The filing identifies selected instruments. Gaps mark years without a qualified amount.{" "}
      {maturities.excluded_schedule && <FilingLink url={maturities.excluded_schedule.url}>Broader schedule includes interest</FilingLink>}
    </p>}
    {maturities.reconciliation && <p className="debt-note">The unresolved reconciliation keeps these buckets out of filing-linked scenarios.</p>}
    <DebtMaturityChart points={points} />
    {maturities.rows.some(({ thereafter }) => thereafter) && <p className="debt-note debt-chart-key">
      The “+” bucket combines all maturities from that year onward.
    </p>}
    <details className="chart-details">
      <summary>View maturity amounts and citations</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Maturity amounts and citations">
        <table aria-label="Debt maturity amounts">
          <thead><tr><th scope="col">Fiscal year</th><th scope="col">USD amount and filing source</th>
            {eligible.size > 0 && <th scope="col">Scenario</th>}</tr></thead>
          <tbody>{rows.map(({ year, fact }) => {
            const label = fact?.thereafter ? `FY${year} and thereafter` : `FY${year}`;
            return <tr key={year}><th scope="row">{label}</th><td>
              {fact ? <AmountLink amount={fact} label={label} /> : "Unquantified"}
            </td>{eligible.size > 0 && <td>{eligible.has(year) && <Link className="view-link"
              href={maturityFundingLink(response.company.cik, note.accession, year, response.context)}
              aria-label={`Model refinancing for FY${year}`}>Model refinancing</Link>}</td>}</tr>;
          })}
          {maturities.reported_total && <tr className="debt-total"><th scope="row">Reported schedule total</th><td>
            <AmountLink amount={maturities.reported_total} label="Reported schedule total" />
          </td>{eligible.size > 0 && <td />}</tr>}</tbody>
        </table>
      </div>
    </details>
    {reconciliation && <p className="debt-note debt-reconciliation">
      Disclosed buckets fall {dollars.format(reconciliation.gross_less_schedule_usd)} short of the gross debt components. The difference is unresolved.{" "}
      <FilingLink url={reconciliation.carrying_amount.url}>Debt reconciliation in filing</FilingLink>
    </p>}
  </section>;
}

function RevolvingCredit({ revolver, cutoff }: { revolver: Note["revolver"]; cutoff: string }) {
  const drawn = revolver.drawn_at_year_end;
  const availability = revolver.reported_net_availability;
  const nominal = drawn === null ? null : revolver.facilities.reduce(
    (total, { commitment }) => total + commitment.amount_usd, 0,
  ) - drawn.amount_usd;

  return <section className="panel debt-panel" aria-labelledby="revolving-heading">
    <div className="panel-heading"><div><h3 id="revolving-heading">Revolving credit</h3><p>Reported as of fiscal year-end</p></div></div>
    <dl className="debt-credit-summary">
      <div><dt>Reported net availability</dt><dd>{availability
        ? <AmountLink amount={availability} label="Reported net availability" /> : "Unquantified"}</dd></div>
      <div><dt>Draws at year-end</dt><dd>{drawn
        ? <AmountLink amount={drawn} label="Draws at year-end" /> : "Unquantified"}</dd></div>
      <div><dt>Nominal undrawn<small>Commitments less reported draws</small></dt>
        <dd>{nominal === null ? "Unquantified" : dollars.format(nominal)}</dd></div>
      {revolver.adjustments?.map((adjustment) => {
        const label = adjustment.kind === "letters_of_credit_using_facility_capacity"
          ? "Letters of credit using facility capacity" : "Reported availability adjustment";
        return <div key={adjustment.url}><dt>{label}</dt><dd><AmountLink amount={adjustment} label={label} /></dd></div>;
      })}
    </dl>
    <ul className="debt-facilities" aria-label="Reviewed revolving facilities">
      {revolver.facilities.map(({ name, commitment, expiry }) => {
        const dayPrecision = expiry.precision === "day";
        const expiryLabel = dayPrecision ? day.format(new Date(expiry.value)) : month.format(new Date(`${expiry.value}-01`));
        const reached = dayPrecision ? expiry.value <= cutoff : expiry.value < cutoff.slice(0, 7);
        return <li key={commitment.url}>
          <h4>{name}</h4>
          <dl>
            <div><dt>Commitment</dt><dd><AmountLink amount={commitment} label={`${name} commitment`} /></dd></div>
            <div><dt>Stated expiry</dt><dd><FilingLink url={expiry.url} label={`${name} expiry filing source, ${expiryLabel}`}>
              {expiryLabel}
            </FilingLink>{!dayPrecision && <small>Month precision</small>}</dd></div>
          </dl>
          {reached && <p className="debt-expired">Stated expiry reached by the selected cutoff. Renewal status is unverified here.</p>}
        </li>;
      })}
    </ul>
    <p className="debt-note debt-scope">
      {revolver.scope_note}
      {revolver.activity_evidence && <>{" "}<FilingLink url={revolver.activity_evidence.url}>Quarter activity in filing</FilingLink></>}
    </p>
  </section>;
}

export function DebtNotesView({ cik, context, included, reloadDataset }: {
  cik: string; context: Context; included: boolean; reloadDataset: () => void;
}) {
  const [load, setLoad] = useState<Load>();
  const [attempt, retry] = useState(0);
  const params = new URLSearchParams({ mode: context.mode, expected_dataset_version: context.dataset_version });
  if (context.mode === "filed_by" && context.filed_by) params.set("filed_by", context.filed_by);
  if (context.mode === "platform_snapshot") params.set("dataset_version", context.dataset_version);
  const path = included ? `/api/v1/companies/${cik}/debt-notes?${params}` : null;

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    async function fetchNote(url: string) {
      try {
        const result = await fetch(url, { cache: "no-store", signal: controller.signal });
        const body = await result.json().catch(() => null);
        if (controller.signal.aborted) return;
        if (!result.ok || !body) {
          setLoad({ path: url, attempt, staleCatalog: result.status === 409,
            error: typeof body?.detail === "string" ? body.detail : "The selected debt evidence could not be loaded." });
          return;
        }
        setLoad({ path: url, attempt, response: body as Response });
      } catch (error) {
        if (!controller.signal.aborted) {
          setLoad({ path: url, attempt, error: error instanceof Error ? error.message : "The debt evidence could not be loaded." });
        }
      }
    }
    void fetchNote(path);
    return () => controller.abort();
  }, [path, attempt]);

  const current = load?.path === path && load.attempt === attempt ? load : undefined;
  const response = current?.response;
  if (!path) return <div className="panel notice" role="status">{unavailable.not_in_snapshot}</div>;
  if (current?.error) return <div className="panel notice error" role="alert">
    <p>{current.error}</p>
    {current.staleCatalog
      ? <Button type="button" onClick={reloadDataset}>Reload dataset</Button>
      : <Button type="button" onClick={() => retry((value) => value + 1)}>Retry debt notes</Button>}
  </div>;
  if (!response) return <div className="panel notice" role="status">Loading reviewed debt notes…</div>;
  if (!response.note) return <div className="panel notice" role="status">
    {response.status === "available" ? "The reviewed debt note is unavailable." : unavailable[response.status]}
  </div>;

  const note = response.note;
  return <section className="debt-view" aria-labelledby="debt-heading">
    <header className="panel debt-provenance">
      <div>
        <h2 id="debt-heading">Debt and revolving credit</h2>
        <p>Fiscal year ended {day.format(new Date(note.report_end))} · Filed {day.format(new Date(note.filed_on))}</p>
        <p>Accepted {eastern.format(new Date(note.accepted_at))} New York time · Dataset {response.context.dataset_version}</p>
      </div>
      <FilingLink url={note.filing_url}>SEC 10-K {note.accession}</FilingLink>
    </header>
    <div className="debt-grid">
      <MaturitySchedule response={response} note={note} />
      <RevolvingCredit revolver={note.revolver} cutoff={response.context.filed_by ?? coverageEnd(response.context)} />
    </div>
  </section>;
}
