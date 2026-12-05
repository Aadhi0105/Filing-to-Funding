import { analystAuth, workspaceEnabled, workspaceSameOrigin } from "../../../analyst-auth";

const authEndpoints = new Set(["sign-in/email", "sign-up/email", "sign-out"]);

export async function POST(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const headers = { "Cache-Control": "private, no-store" };
  const path = (await params).path.join("/");
  if (!workspaceEnabled(request.headers) || !authEndpoints.has(path)) {
    return new Response(null, { status: 404, headers });
  }
  if (!workspaceSameOrigin(request.headers)) {
    return new Response(null, { status: 403, headers });
  }
  // All permitted requests come from the same local browser origin. Use a fixed
  // loopback address for the auth library's rate limit, ignoring client IP headers.
  const authHeaders = new Headers(request.headers);
  authHeaders.set("x-forwarded-for", "127.0.0.1");
  const authRequest = new Request(request.url, {
    method: "POST",
    headers: authHeaders,
    body: await request.text(),
  });
  const response = await analystAuth().handler(authRequest);
  response.headers.set("Cache-Control", headers["Cache-Control"]);
  return response;
}
