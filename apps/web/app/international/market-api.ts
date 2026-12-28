import "server-only";
import { headers } from "next/headers";
import { hostedApiConnection } from "../hosted-api";

export async function marketFetch(market: "japan" | "uk", path: string, parameters?: URLSearchParams): Promise<Response | null> {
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
    const url = new URL("/api/v1/" + market + "/" + path, base);
    if (parameters) url.search = parameters.toString();
    return await fetch(url, {
      headers: outgoing, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(6000),
    });
  } catch {
    return null;
  }
}
