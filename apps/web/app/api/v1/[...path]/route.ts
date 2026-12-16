import { japanDatasetsEnabled, publicResearchEnabled } from "../../../feature-flags";
import { hostedApiConnection } from "../../../hosted-api";

const publicRead = /^(?:datasets|companies|overview|peers|funding\/curve|companies\/[0-9]{10}\/(?:periods|analysis|filings|debt-notes|export\.csv))$/;
const japanReads = new Set(["japan/datasets", "japan/liquidity"]);
const publicPosts = new Set(["funding/scenario"]);
if (publicResearchEnabled) for (const tool of ["research-tools", "research-briefs"]) publicPosts.add(tool);
if (process.env.NEXT_PUBLIC_FILING_ASSISTANT_ENABLED === "1") publicPosts.add("filing-assistant");
const maxBodySize = 4096;

async function requestBody(request: Request) {
  const reader = request.body?.getReader();
  if (!reader) return new Uint8Array();
  const data = new Uint8Array(maxBodySize);
  let offset = 0;
  try {
    for (;;) {
      const chunk = await reader.read();
      if (chunk.done) return data.subarray(0, offset);
      if (offset + chunk.value.length > data.length) {
        await reader.cancel();
        return null;
      }
      data.set(chunk.value, offset);
      offset += chunk.value.length;
    }
  } finally {
    reader.releaseLock();
  }
}

async function forward(request: Request) {
  const incoming = new URL(request.url);
  const path = incoming.pathname.slice("/api/v1/".length);
  const allowedRead = publicRead.test(path) || (japanDatasetsEnabled && japanReads.has(path));
  if (request.method === "POST" ? !publicPosts.has(path) : !allowedRead) {
    return Response.json({ detail: "Unknown API route" }, { status: 404 });
  }
  const connection = hostedApiConnection(request.headers.get("x-vercel-oidc-token"));
  if (!connection) return Response.json({ detail: "API identity unavailable" }, { status: 503 });

  try {
    const headers = new Headers();
    let body: Uint8Array<ArrayBuffer> | undefined;
    if (request.method === "POST") {
      const type = request.headers.get("content-type") ?? "";
      if (type.split(";")[0].trim().toLowerCase() !== "application/json") {
        return Response.json({ detail: "Expected application/json" }, { status: 415 });
      }
      const bounded = await requestBody(request);
      if (!bounded) return Response.json({ detail: "Request too large" }, { status: 413 });
      body = bounded;
      headers.set("Content-Type", "application/json");
    }
    headers.set("Authorization", await connection.authorization());
    const upstream = await fetch(connection.base + "/api/v1/" + path + incoming.search, {
      method: request.method, headers, body, redirect: "error",
      cache: "no-store", signal: AbortSignal.timeout(15000),
    });
    const outgoing = new Headers({ "Cache-Control": "private, no-store" });
    for (const key of ["Content-Type", "Content-Disposition", "Retry-After"]) {
      const value = upstream.headers.get(key);
      if (value) outgoing.set(key, value);
    }
    return new Response(upstream.body, { status: upstream.status, headers: outgoing });
  } catch {
    return Response.json({ detail: "The API is unavailable" }, { status: 503 });
  }
}

export const GET = forward;
export const POST = forward;
