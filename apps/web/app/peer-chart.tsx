import type { ReactNode } from "react";

type Row = { ticker: string; value: string | null | undefined; shown: string; reason: string };

/** Bars for the rows of the comparison table, in the same order. The table is the accessible version. */
export function PeerChart({ rows, title }: { rows: Row[]; title: ReactNode }) {
  const charted = rows.flatMap((row) => row.value == null ? [] : [{ ...row, amount: Number(row.value) }]);
  const excluded = rows.filter((row) => row.value == null);
  const low = Math.min(0, ...charted.map(({ amount }) => amount));
  const span = Math.max(0, ...charted.map(({ amount }) => amount)) - low || 1;
  const percent = (value: number) => `${value / span * 100}%`;
  return <section className="panel research-section peer-chart" aria-labelledby="peer-chart-heading">
    <div className="panel-heading"><div><h2 id="peer-chart-heading">{title}</h2>
      <p>Listed alphabetically, not ranked. The table below has the same values.</p></div></div>
    {charted.length ? <div className="peer-bars" aria-hidden="true" data-testid="peer-bars">
      {charted.map(({ ticker, amount, shown }) => <div key={ticker} className="peer-bar">
        <span>{ticker}</span>
        <div className="peer-track">
          <i className={amount < 0 ? "negative" : undefined}
            style={{ left: percent(Math.min(amount, 0) - low), width: percent(Math.abs(amount)) }} />
          {low < 0 && <b style={{ left: percent(-low) }} />}
        </div>
        <span>{shown}</span>
      </div>)}
    </div> : <p className="research-body">No company has a comparable value for this period.</p>}
    {excluded.length > 0 && <p className="peer-excluded">Not in the chart: {excluded.map(({ ticker, reason }) =>
      `${ticker} (${reason})`).join(", ")}.</p>}
  </section>;
}
