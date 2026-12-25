import { analystAuth, hostedAnalystPilot, workspaceEnabled, workspaceSameOrigin } from "../../../analyst-auth";

const localEndpoints = new Set(["sign-in/email", "sign-up/email", "sign-out"]);
const hostedEndpoints = new Set(["sign-in/social", "sign-out"]);
const cacheHeaders = { "Cache-Control": "private, no-store" };

type Route = { params: Promise<{ path: string[] }> };

async function handle(request: Request, body?: string) {
  const headers = new Headers(request.headers);
  // One shared auth budget for the small pilot. Ignore client-supplied forwarding headers.
  headers.set("x-forwarded-for", "127.0.0.1");
  if (body !== undefined) {
    headers.delete("content-length");
    if (hostedAnalystPilot()) headers.set("content-type", "application/json");
  }
  const authRequest = new Request(request.url, { method: request.method, headers, body });
  const response = await analystAuth().handler(authRequest);
  const responseHeaders = new Headers(response.headers);
  responseHeaders.set("Cache-Control", cacheHeaders["Cache-Control"]);
  return new Response(response.body, { status: response.status, headers: responseHeaders });
}

export async function POST(request: Request, { params }: Route) {
  const path = (await params).path.join("/");
  const endpoints = hostedAnalystPilot() ? hostedEndpoints : localEndpoints;
  if (!workspaceEnabled(request.headers) || !endpoints.has(path)) {
    return new Response(null, { status: 404, headers: cacheHeaders });
  }
  if (!workspaceSameOrigin(request.headers)) {
    return new Response(null, { status: 403, headers: cacheHeaders });
  }
  // Accept only the server-configured Google authorization-code flow and fixed redirects.
  if (path === "sign-in/social") {
    return handle(request, JSON.stringify({
      provider: "google",
      callbackURL: "/workspace",
      errorCallbackURL: "/workspace?sign-in=failed",
    }));
  }
  return handle(request, hostedAnalystPilot() ? "{}" : await request.text());
}

export async function GET(request: Request, { params }: Route) {
  if (!hostedAnalystPilot() || !workspaceEnabled(request.headers) ||
      (await params).path.join("/") !== "callback/google") {
    return new Response(null, { status: 404, headers: cacheHeaders });
  }
  return handle(request);
}
