import "server-only";
import { headers } from "next/headers";
import type { components } from "../../api-types";
import { hostedApiConnection } from "../../hosted-api";

type JapanResponses = {
  datasets: components["schemas"]["JapanCatalog"];
  liquidity: components["schemas"]["JapanLiquidity"];
  history: components["schemas"]["JapanHistory"];
};

export async function japanRead<Path extends keyof JapanResponses>(
  path: Path, parameters?: URLSearchParams,
): Promise<JapanResponses[Path] | null> {
  const response = await japanFetch(path, parameters);
  return response?.ok ? await response.json().catch(() => null) as JapanResponses[Path] | null : null;
}

/** An API released before history was added answers 404. Callers then leave the chart out. */
export async function japanHistory(parameters: URLSearchParams) {
  const response = await japanFetch("history", parameters);
  if (response?.status === 404) return undefined;
  return response?.ok ? await response.json().catch(() => null) as JapanResponses["history"] | null : null;
}

async function japanFetch(path: keyof JapanResponses, parameters?: URLSearchParams): Promise<Response | null> {
  try {
    let base: string;
    const outgoing = new Headers();
    if (process.env.FILING_GCP_WIF_PROVIDER) {
      const connection = hostedApiConnection((await headers()).get("x-vercel-oidc-token"));
      if (!connection) return null;
      base = connection.base;
      outgoing.set("Authorization", await connection.authorization());
    } else {
      const configured = new URL(process.env.FILING_API_ORIGIN || "http://127.0.0.1:8000");
      if (!["http:", "https:"].includes(configured.protocol) || configured.username || configured.password ||
          configured.pathname !== "/" || configured.search || configured.hash) return null;
      base = configured.origin;
    }
    const url = new URL("/api/v1/japan/" + path, base);
    if (parameters) url.search = parameters.toString();
    return await fetch(url, {
      headers: outgoing, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(6000),
    });
  } catch {
    return null;
  }
}
