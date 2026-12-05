import "server-only";
import type { components } from "../api-types";
import { withAnalystOwner } from "./personal-workspace";

type Model = components["schemas"];
type SavedFunding = {
  id: string;
  name: string;
  snapshot_id: string;
  request: Model["ScenarioInputs"];
  result: Model["Scenario"];
};
export type SavedFundingSummary = {
  id: string;
  name: string;
  dataset_version: string;
  incremental_interest_usd: string;
};

export function fundingList(owner: string) {
  return withAnalystOwner(owner, async (database) => (await database.query<SavedFundingSummary>(
    `SELECT id, name, result #>> '{context,dataset_version}' AS dataset_version,
       result ->> 'incremental_interest_usd' AS incremental_interest_usd
     FROM analyst.saved_funding WHERE owner_id = $1 ORDER BY created_at DESC, id DESC`,
    [owner],
  )).rows);
}

export function getFunding(owner: string, id: string) {
  return withAnalystOwner(owner, async (database) => (await database.query<SavedFunding>(
    "SELECT id, name, snapshot_id, request, result FROM analyst.saved_funding WHERE owner_id = $1 AND id = $2",
    [owner, id],
  )).rows[0]);
}

export function insertFunding(owner: string, name: string, snapshotId: string, request: Model["ScenarioInputs"], result: Model["Scenario"]) {
  return withAnalystOwner(owner, async (database) => (await database.query<{ id: string }>(
    "INSERT INTO analyst.saved_funding (owner_id, name, snapshot_id, request, result) VALUES ($1, $2, $3, $4, $5) RETURNING id",
    [owner, name, snapshotId, request, result],
  )).rows[0].id);
}

export function deleteFunding(owner: string, id: string) {
  return withAnalystOwner(owner, async (database) => (await database.query(
    "DELETE FROM analyst.saved_funding WHERE owner_id = $1 AND id = $2", [owner, id],
  )).rowCount === 1);
}
