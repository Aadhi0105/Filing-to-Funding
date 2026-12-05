import "server-only";
import type { PoolClient } from "pg";
import { analystDatabase } from "../analyst-auth";

type WorkspaceRow = { name: string };

export async function withAnalystOwner<T>(owner: string, work: (database: PoolClient) => Promise<T>) {
  const connection = await analystDatabase().connect();
  try {
    await connection.query("BEGIN");
    await connection.query("SELECT set_config('filing.analyst_id', $1, true)", [owner]);
    const result = await work(connection);
    await connection.query("COMMIT");
    connection.release();
    return result;
  } catch (error) {
    // Release a failed transaction without returning its connection to the pool.
    connection.release(true);
    throw error;
  }
}

function useOwnedWorkspace(owner: string, name?: string) {
  return withAnalystOwner(owner, async (connection) => {
    const result = name === undefined
      ? await connection.query<WorkspaceRow>(
          "SELECT name FROM analyst.personal_workspace WHERE owner_id = $1", [owner],
        )
      : await connection.query<WorkspaceRow>(
          `INSERT INTO analyst.personal_workspace (owner_id, name) VALUES ($1, $2)
           ON CONFLICT (owner_id) DO UPDATE SET name = EXCLUDED.name
           RETURNING name`,
          [owner, name],
        );
    return result.rows[0]?.name ?? "My workspace";
  });
}

export function personalWorkspace(owner: string) {
  return useOwnedWorkspace(owner);
}

export function renamePersonalWorkspace(owner: string, name: string) {
  return useOwnedWorkspace(owner, name);
}
