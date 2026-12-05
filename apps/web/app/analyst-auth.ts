import "server-only";
import { betterAuth } from "better-auth";
import { Pool } from "pg";

function workspaceOrigin() {
  if (process.env.NEXT_PUBLIC_FILING_ANALYST_WORKSPACE !== "1" || process.env.VERCEL) return null;

  const origin = process.env.BETTER_AUTH_URL;
  if (!origin || !/^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/.test(origin)) {
    throw new Error("Set BETTER_AUTH_URL to the local workspace origin, including its port.");
  }
  return new URL(origin);
}

export function workspaceEnabled(requestHeaders: Headers) {
  return workspaceOrigin()?.host === requestHeaders.get("host");
}

export function workspaceSameOrigin(requestHeaders: Headers) {
  return workspaceEnabled(requestHeaders) && workspaceOrigin()?.origin === requestHeaders.get("origin");
}

let pool: Pool | undefined;

export function analystDatabase() {
  if (pool) return pool;

  const connectionString = process.env.FILING_ANALYST_DATABASE_URL;
  if (!connectionString) throw new Error("Set FILING_ANALYST_DATABASE_URL for the private workspace database.");
  pool = new Pool({
    connectionString,
    options: "-c search_path=analyst",
    max: 4,
    connectionTimeoutMillis: 3000,
    statement_timeout: 3000,
  });
  pool.on("error", () => console.error("An idle analyst database connection failed."));
  return pool;
}

function createAuth() {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret || secret.length < 32) throw new Error("Set a random BETTER_AUTH_SECRET of at least 32 characters.");

  return betterAuth({
    appName: "Filing-to-Funding",
    baseURL: workspaceOrigin()!.origin,
    secret,
    basePath: "/workspace/api",
    database: analystDatabase(),
    emailAndPassword: { enabled: true, minPasswordLength: 12, maxPasswordLength: 128 },
    session: { expiresIn: 60 * 60 * 24, disableSessionRefresh: true },
    rateLimit: { enabled: true, storage: "database" },
    advanced: {
      defaultCookieAttributes: { path: "/workspace" },
      ipAddress: { ipAddressHeaders: ["x-forwarded-for"] },
    },
  });
}

let auth: ReturnType<typeof createAuth> | undefined;

export function analystAuth() {
  auth ??= createAuth();
  return auth;
}

export async function analystSession(requestHeaders: Headers) {
  if (!workspaceEnabled(requestHeaders)) return null;
  return analystAuth().api.getSession({ headers: requestHeaders });
}
