import { NextResponse, type NextRequest } from "next/server";
import { hostedWorkspaceAlertsEnabled, hostedWorkspaceResearchEnabled } from "./app/workspace/research-access";

export function proxy(request: NextRequest) {
  if (process.env.FILING_ANALYST_HOSTED !== "1") return NextResponse.next();

  const { pathname } = request.nextUrl;
  if (pathname === "/workspace" || pathname.startsWith("/workspace/api/") ||
      pathname.startsWith("/_next/static/") || pathname === "/favicon.ico" ||
      (pathname === "/workspace/funding" && hostedWorkspaceResearchEnabled()) ||
      (pathname === "/workspace/alerts" && hostedWorkspaceAlertsEnabled())) {
    return NextResponse.next();
  }
  if (pathname === "/" && (request.method === "GET" || request.method === "HEAD")) {
    const response = NextResponse.redirect(new URL("/workspace", process.env.BETTER_AUTH_URL));
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
  return new NextResponse(null, { status: 404, headers: { "Cache-Control": "no-store" } });
}
