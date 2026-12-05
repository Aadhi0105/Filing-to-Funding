\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE analyst.saved_funding (
    owner_id text NOT NULL REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80 AND btrim(name) <> ''),
    snapshot_id text NOT NULL CHECK (snapshot_id ~ '^[a-f0-9]{64}$'),
    request jsonb NOT NULL CHECK (jsonb_typeof(request) = 'object'),
    result jsonb NOT NULL CHECK (jsonb_typeof(result) = 'object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner_id, id)
);
ALTER TABLE analyst.saved_funding ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyst.saved_funding FORCE ROW LEVEL SECURITY;
CREATE POLICY saved_funding_owner ON analyst.saved_funding TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

REVOKE ALL ON analyst.saved_funding FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON analyst.saved_funding TO ftf_analyst_app;

COMMIT;
