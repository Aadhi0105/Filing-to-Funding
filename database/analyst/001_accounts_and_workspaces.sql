\set ON_ERROR_STOP on
BEGIN;

-- Apply as the owner of the separate analyst database after creating its runtime login.
CREATE SCHEMA IF NOT EXISTS analyst;
REVOKE ALL ON SCHEMA analyst FROM PUBLIC;
SET LOCAL search_path = analyst;

-- Better Auth 1.7.29 PostgreSQL schema, including its database rate limiter.
CREATE TABLE "user" (
    "id" text PRIMARY KEY,
    "name" text NOT NULL,
    "email" text NOT NULL UNIQUE,
    "emailVerified" boolean NOT NULL,
    "image" text,
    "createdAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE "session" (
    "id" text PRIMARY KEY,
    "expiresAt" timestamptz NOT NULL,
    "token" text NOT NULL UNIQUE,
    "createdAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" timestamptz NOT NULL,
    "ipAddress" text,
    "userAgent" text,
    "userId" text NOT NULL REFERENCES "user" ("id") ON DELETE CASCADE
);
CREATE TABLE "account" (
    "id" text PRIMARY KEY,
    "accountId" text NOT NULL,
    "providerId" text NOT NULL,
    "userId" text NOT NULL REFERENCES "user" ("id") ON DELETE CASCADE,
    "accessToken" text,
    "refreshToken" text,
    "idToken" text,
    "accessTokenExpiresAt" timestamptz,
    "refreshTokenExpiresAt" timestamptz,
    "scope" text,
    "password" text,
    "createdAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE "verification" (
    "id" text PRIMARY KEY,
    "identifier" text NOT NULL,
    "value" text NOT NULL,
    "expiresAt" timestamptz NOT NULL,
    "createdAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE "rateLimit" (
    "id" text PRIMARY KEY,
    "key" text NOT NULL UNIQUE,
    "count" integer NOT NULL,
    "lastRequest" bigint NOT NULL
);
CREATE INDEX "session_userId_idx" ON "session" ("userId");
CREATE INDEX "account_userId_idx" ON "account" ("userId");
CREATE INDEX "verification_identifier_idx" ON "verification" ("identifier");

CREATE TABLE personal_workspace (
    owner_id text PRIMARY KEY REFERENCES "user" ("id") ON DELETE CASCADE,
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80 AND btrim(name) <> '')
);
ALTER TABLE personal_workspace ENABLE ROW LEVEL SECURITY;
ALTER TABLE personal_workspace FORCE ROW LEVEL SECURITY;
CREATE POLICY workspace_owner ON personal_workspace TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

REVOKE ALL ON ALL TABLES IN SCHEMA analyst FROM PUBLIC;
GRANT USAGE ON SCHEMA analyst TO ftf_analyst_app;
GRANT SELECT, INSERT, UPDATE ON "user", "account" TO ftf_analyst_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON "session", "verification", "rateLimit" TO ftf_analyst_app;
GRANT SELECT, INSERT, UPDATE (name) ON personal_workspace TO ftf_analyst_app;

COMMIT;
