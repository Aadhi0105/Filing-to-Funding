\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE analyst.pilot_admission (
    email text PRIMARY KEY CHECK (email = lower(email) AND email ~ '^[^@[:space:]]+@gmail[.]com$'),
    expires_at timestamptz NOT NULL,
    owner_id text UNIQUE REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    revoked_at timestamptz
);

REVOKE ALL ON analyst.pilot_admission FROM PUBLIC;
GRANT SELECT, UPDATE (owner_id) ON analyst.pilot_admission TO ftf_analyst_app;

CREATE UNIQUE INDEX pilot_google_subject ON analyst."account" ("accountId") WHERE "providerId" = 'google';

ALTER TABLE analyst."account" ADD CONSTRAINT pilot_google_account_without_tokens
    CHECK ("providerId" <> 'google' OR
        ("accessToken" IS NULL AND "refreshToken" IS NULL AND "idToken" IS NULL
         AND "accessTokenExpiresAt" IS NULL AND "refreshTokenExpiresAt" IS NULL AND "scope" IS NULL));

-- The account insert and admission consumption succeed or roll back together.
CREATE FUNCTION analyst.bind_google_pilot_account() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog, analyst
AS $$
BEGIN
    UPDATE analyst.pilot_admission AS admission
    SET owner_id = NEW."userId"
    FROM analyst."user" AS enrolled
    WHERE enrolled."id" = NEW."userId"
      AND enrolled."emailVerified"
      AND admission.email = enrolled."email"
      AND admission.owner_id IS NULL
      AND admission.revoked_at IS NULL
      AND admission.expires_at > now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Pilot admission unavailable' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION analyst.bind_google_pilot_account() FROM PUBLIC;
CREATE TRIGGER bind_google_pilot_account
    AFTER INSERT ON analyst."account" FOR EACH ROW
    WHEN (NEW."providerId" = 'google')
    EXECUTE FUNCTION analyst.bind_google_pilot_account();

COMMIT;
