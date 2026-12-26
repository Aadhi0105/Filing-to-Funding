import "server-only";
import { readFileSync } from "node:fs";
import { betterAuth } from "better-auth";
import { Pool } from "pg";

export function hostedAnalystPilot() {
  return process.env.FILING_ANALYST_HOSTED === "1";
}

function workspaceOrigin() {
  if (process.env.VERCEL) return null;
  const hosted = hostedAnalystPilot();
  if (!hosted && process.env.NEXT_PUBLIC_FILING_ANALYST_WORKSPACE !== "1") return null;

  const origin = process.env.BETTER_AUTH_URL || "";
  if (hosted ? !/^https:\/\/[a-z\d][a-z\d.-]+(?::\d+)?$/i.test(origin)
    : !/^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/.test(origin)) {
    throw new Error("Set BETTER_AUTH_URL to the exact workspace origin.");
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
  const hosted = hostedAnalystPilot();
  const certificate = process.env.FILING_ANALYST_DATABASE_CA_FILE;
  if (hosted && (!certificate || new URL(connectionString).search)) {
    throw new Error("Configure the hosted database CA and a PostgreSQL URL without query options.");
  }
  pool = new Pool({
    connectionString,
    ...(hosted
      ? { ssl: { ca: readFileSync(certificate!, "utf8"), rejectUnauthorized: true } }
      : { options: "-c search_path=analyst" }),
    max: 4,
    connectionTimeoutMillis: 3000,
    statement_timeout: 3000,
  });
  pool.on("error", () => console.error("An idle analyst database connection failed."));
  return pool;
}

export async function activeAdmission(ownerId: string) {
  const { rowCount } = await analystDatabase().query(
    `SELECT 1 FROM analyst.pilot_admission
     WHERE owner_id = $1 AND revoked_at IS NULL AND expires_at > now()`,
    [ownerId],
  );
  return rowCount === 1;
}

function createAuth() {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret || secret.length < 32) throw new Error("Set a random BETTER_AUTH_SECRET of at least 32 characters.");
  const hosted = hostedAnalystPilot();
  const clientId = process.env.FILING_ANALYST_GOOGLE_CLIENT_ID;
  const clientSecret = process.env.FILING_ANALYST_GOOGLE_CLIENT_SECRET;
  if (hosted && (!clientId || !clientSecret)) throw new Error("Configure the pilot Google OAuth client.");

  return betterAuth({
    appName: "Filing-to-Funding",
    baseURL: workspaceOrigin()!.origin,
    secret,
    basePath: "/workspace/api",
    database: analystDatabase(),
    emailAndPassword: { enabled: !hosted, minPasswordLength: 12, maxPasswordLength: 128 },
    session: { expiresIn: 60 * 60 * 24, disableSessionRefresh: true, cookieCache: { enabled: false } },
    rateLimit: {
      enabled: true,
      storage: "database",
      ...(hosted ? { customRules: { "/sign-in/social": { window: 60, max: 12 } } } : {}),
    },
    advanced: {
      useSecureCookies: hosted,
      defaultCookieAttributes: { path: "/workspace", sameSite: "lax", httpOnly: true },
      ipAddress: { ipAddressHeaders: ["x-forwarded-for"] },
    },
    ...(hosted ? {
      socialProviders: { google: {
        clientId: clientId!, clientSecret: clientSecret!, includeGrantedScopes: false, accessType: "online",
      } },
      account: { accountLinking: { enabled: false }, updateAccountOnSignIn: false },
      logger: { disabled: true },
      onAPIError: { errorURL: "/workspace?sign-in=failed" },
      databaseHooks: {
        user: { create: { before: async (user) => {
          if (!user.emailVerified || !user.email.endsWith("@gmail.com")) return false;
          return { data: { ...user, name: "Analyst", image: null } };
        } } },
        account: { create: { before: async (account) => ({
          data: {
            ...account,
            accessToken: undefined, refreshToken: undefined, idToken: undefined, scope: undefined,
            accessTokenExpiresAt: undefined, refreshTokenExpiresAt: undefined,
          },
        }) } },
        session: { create: { before: async (session) => activeAdmission(session.userId) } },
      },
    } : {}),
  });
}

let auth: ReturnType<typeof createAuth> | undefined;

export function analystAuth() {
  auth ??= createAuth();
  return auth;
}

export async function analystSession(requestHeaders: Headers) {
  if (!workspaceEnabled(requestHeaders)) return null;
  const session = await analystAuth().api.getSession({ headers: requestHeaders });
  if (session && hostedAnalystPilot() && !await activeAdmission(session.user.id)) return null;
  return session;
}
