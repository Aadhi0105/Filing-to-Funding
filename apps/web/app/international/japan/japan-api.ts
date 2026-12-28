import "server-only";
import type { components } from "../../api-types";
import { marketFetch } from "../market-api";

type JapanResponses = {
  datasets: components["schemas"]["JapanCatalog"];
  liquidity: components["schemas"]["JapanLiquidity"];
  history: components["schemas"]["JapanHistory"];
};

export async function japanRead<Path extends keyof JapanResponses>(
  path: Path, parameters?: URLSearchParams,
): Promise<JapanResponses[Path] | null> {
  const response = await marketFetch("japan", path, parameters);
  return response?.ok ? await response.json().catch(() => null) as JapanResponses[Path] | null : null;
}

/** An API released before history was added answers 404. Callers then leave the chart out. */
export async function japanHistory(parameters: URLSearchParams) {
  const response = await marketFetch("japan", "history", parameters);
  if (response?.status === 404) return undefined;
  return response?.ok ? await response.json().catch(() => null) as JapanResponses["history"] | null : null;
}
