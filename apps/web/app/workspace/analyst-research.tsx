import Link from "next/link";
import { Bookmark, GitCompareArrows } from "lucide-react";
import { PeerResultTable } from "../research-workspace";
import { peerDurations, peerMetrics } from "../peer-settings";
import { ComparisonForm, RemoveResearchItem, WatchlistForm } from "./research-forms";
import { companyCatalog, comparePeers, datasetCatalog } from "./research-data";
import { workspaceResearch } from "./workspace-research-store";

type Selection = {
  watchlist?: string | string[];
  edit_watchlist?: string | string[];
  comparison?: string | string[];
};

function readableDate(value: string) {
  return new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value));
}

export async function AnalystResearch({ owner, selection, hosted }: { owner: string; selection: Selection; hosted?: boolean }) {
  const [{ watchlists, comparisons }, companyResponse, catalog] = await Promise.all([
    workspaceResearch(owner), companyCatalog().catch(() => null), datasetCatalog().catch(() => null),
  ]);
  const companies = companyResponse?.companies ?? [];
  const byCik = new Map(companies.map((company) => [company.cik, company]));
  const tickers = (ciks: string[]) => ciks.map((cik) => byCik.get(cik)?.ticker ?? cik).join(" · ");
  const edit = watchlists.find((item) => item.id === selection.edit_watchlist);
  const seed = watchlists.find((item) => item.id === selection.watchlist);
  const saved = comparisons.find((item) => item.id === selection.comparison);
  const withRetainedIssuers = (ciks: string[] = []) => [...companies, ...ciks.filter((cik) => !byCik.has(cik))
    .map((cik) => ({ cik, ticker: cik, name: "Outside the current catalog" }))];
  const result = saved ? await comparePeers(saved).catch(() => null) : null;
  const matchesPin = result && saved && result.context.methodology_version === saved.methodology_version &&
    result.context.filing_cutoff === saved.filing_cutoff;

  return <>
    {selection.comparison && <section className="analyst-replay" id="comparison-result" aria-label="Saved comparison results">
      {saved ? <>
        <div className="panel analyst-replay-info">
          <div><h2>{saved.name}</h2>
            <p>{saved.dataset_version} · SEC filings through {readableDate(saved.filing_cutoff)} · {peerDurations[saved.duration]}</p>
          </div>
          <Link className="text-button" href="/workspace#comparisons">Back to saved comparisons</Link>
        </div>
        {matchesPin ? <PeerResultTable result={result} explorerOrigin={hosted ? "https://filing-to-funding.vercel.app" : undefined} /> : <p className="panel notice error" role="status">
          The saved snapshot or its original methodology is currently unavailable.
        </p>}
      </> : <p className="panel notice" role="status">This saved comparison is unavailable.</p>}
    </section>}
    <div className="analyst-research-grid">
      <section className="panel analyst-research-card" id="watchlists" aria-labelledby="watchlist-heading">
        <header className="analyst-section-heading">
          <Bookmark size={20} aria-hidden="true" />
          <div><h2 id="watchlist-heading">Watchlists</h2><p>Group the issuers you follow.</p></div>
        </header>
        {watchlists.length === 0 ? <p className="analyst-empty">You have no watchlists yet.</p> : (
          <ul className="analyst-saved-list">
            {watchlists.map((item) => <li key={item.id}>
              <h3>{item.name}</h3><p>{tickers(item.ciks)}</p>
              <div className="analyst-item-actions">
                <Link href={`/workspace?edit_watchlist=${item.id}#watchlists`}>Edit</Link>
                {item.ciks.length > 1 && <Link href={`/workspace?watchlist=${item.id}#new-comparison`}>Use in comparison</Link>}
                <RemoveResearchItem id={item.id} kind="watchlist" name={item.name} />
              </div>
            </li>)}
          </ul>
        )}
        {companyResponse ? <WatchlistForm key={edit?.id ?? "new"} companies={withRetainedIssuers(edit?.ciks)} watchlist={edit} />
          : <p className="analyst-empty">The company catalog is unavailable. Stored watchlists can still be viewed or removed.</p>}
      </section>
      <section className="panel analyst-research-card" id="comparisons" aria-labelledby="comparisons-heading">
        <header className="analyst-section-heading">
          <GitCompareArrows size={20} aria-hidden="true" />
          <div><h2 id="comparisons-heading">Saved comparisons</h2><p>Reopen an exact snapshot, metric and period.</p></div>
        </header>
        {comparisons.length === 0 ? <p className="analyst-empty">You have no saved comparisons yet.</p> : (
          <ul className="analyst-saved-list">
            {comparisons.map((item) => <li key={item.id}>
              <h3><Link href={`/workspace?comparison=${item.id}#comparison-result`}>{item.name}</Link></h3>
              <p>{tickers(item.ciks)}</p>
              <p>{peerMetrics[item.metric]} · {peerDurations[item.duration]} · {readableDate(item.period_end)} · {item.dataset_version}</p>
              <div className="analyst-item-actions"><RemoveResearchItem id={item.id} kind="comparison" name={item.name} /></div>
            </li>)}
          </ul>
        )}
        <div id="new-comparison">
          {companyResponse && catalog ? <ComparisonForm key={seed?.id ?? "new"} companies={withRetainedIssuers(seed?.ciks)}
            catalog={catalog} seed={seed} />
            : <p className="analyst-empty">The research catalog is unavailable. Try again shortly.</p>}
        </div>
      </section>
    </div>
  </>;
}
