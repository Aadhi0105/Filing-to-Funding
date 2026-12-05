import "server-only";

import { withAnalystOwner } from "./personal-workspace";
import type { ComparisonSelection } from "./research-data";

export type Watchlist = { id: string; name: string; ciks: string[] };
export type SavedComparison = Required<ComparisonSelection> & {
  id: string;
  name: string;
  methodology_version: string;
  filing_cutoff: string;
};

export function workspaceResearch(owner: string) {
  return withAnalystOwner(owner, async (database) => {
    const watchlists = await database.query<Watchlist>(
      "SELECT id, name, ciks FROM analyst.watchlist WHERE owner_id = $1 ORDER BY name, id",
      [owner],
    );
    const comparisons = await database.query<SavedComparison>(
      `SELECT id, name, ciks, dataset_version, methodology_version,
          to_char(filing_cutoff, 'YYYY-MM-DD') AS filing_cutoff,
          to_char(period_end, 'YYYY-MM-DD') AS period_end, duration, metric
       FROM analyst.saved_comparison WHERE owner_id = $1 ORDER BY name, id`,
      [owner],
    );
    return { watchlists: watchlists.rows, comparisons: comparisons.rows };
  });
}

export function saveWatchlist(owner: string, name: string, ciks: string[], id: string | null) {
  return withAnalystOwner(owner, async (database) => {
    const result = id
      ? await database.query(
          "UPDATE analyst.watchlist SET name = $3, ciks = $4 WHERE owner_id = $1 AND id = $2",
          [owner, id, name, ciks],
        )
      : await database.query(
          "INSERT INTO analyst.watchlist (owner_id, name, ciks) VALUES ($1, $2, $3)",
          [owner, name, ciks],
        );
    return result.rowCount === 1;
  });
}

export function saveComparison(owner: string, item: Omit<SavedComparison, "id">) {
  return withAnalystOwner(owner, async (database) => {
    const result = await database.query<{ id: string }>(
      `INSERT INTO analyst.saved_comparison
        (owner_id, name, ciks, dataset_version, methodology_version, filing_cutoff, period_end, duration, metric)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING id`,
      [owner, item.name, item.ciks, item.dataset_version, item.methodology_version,
       item.filing_cutoff, item.period_end, item.duration, item.metric],
    );
    return result.rows[0].id;
  });
}

export function deleteWorkspaceItem(owner: string, kind: "watchlist" | "comparison", id: string) {
  return withAnalystOwner(owner, async (database) => {
    const statement = kind === "watchlist"
      ? "DELETE FROM analyst.watchlist WHERE owner_id = $1 AND id = $2"
      : "DELETE FROM analyst.saved_comparison WHERE owner_id = $1 AND id = $2";
    return (await database.query(statement, [owner, id])).rowCount === 1;
  });
}
