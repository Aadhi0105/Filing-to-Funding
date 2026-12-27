\set ON_ERROR_STOP on
-- Pass -v schema=ftf_release_drill for a rehearsal, or ftf_release after separate approval.
-- Requires hosted_catalog.sql, or hosted_rollback_drill.sql for the rehearsal schema.
-- Pass -v reader= with the API reader role. The runner logins and their expiry are configured separately.
BEGIN;
DO $roles$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'ftf_coverage_recorder') THEN
        CREATE ROLE ftf_coverage_recorder NOLOGIN NOCREATEDB NOCREATEROLE NOBYPASSRLS;
        CREATE ROLE ftf_coverage_runner_a NOLOGIN NOCREATEDB NOCREATEROLE NOBYPASSRLS CONNECTION LIMIT 2;
        CREATE ROLE ftf_coverage_runner_b NOLOGIN NOCREATEDB NOCREATEROLE NOBYPASSRLS CONNECTION LIMIT 2;
        GRANT ftf_coverage_recorder TO ftf_coverage_runner_a, ftf_coverage_runner_b WITH INHERIT TRUE, SET FALSE;
    END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS :"schema".coverage_log (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    market text NOT NULL DEFAULT 'US' CHECK (market = 'US'),
    version text NOT NULL CHECK (version ~ '^v[0-9]{4,8}$'),
    snapshot_id text NOT NULL CHECK (snapshot_id ~ '^[a-f0-9]{64}$'),
    run_id text NOT NULL CHECK (run_id ~ '^[a-f0-9]{32}$'),
    outcome text NOT NULL CHECK (outcome IN ('extended', 'unchanged', 'held', 'corrected')),
    starts_on date,
    verified_through date NOT NULL,
    issuers text[] NOT NULL CHECK (cardinality(issuers) > 0),
    checked_at timestamptz NOT NULL,
    evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[a-f0-9]{64}$'),
    findings jsonb NOT NULL CHECK (jsonb_typeof(findings) = 'array'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (snapshot_id, run_id),
    CHECK ((outcome = 'extended') = (starts_on IS NOT NULL)),
    CHECK (starts_on <= verified_through)
);

CREATE OR REPLACE FUNCTION :"schema".protect_coverage_log() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $function$
BEGIN
    RAISE EXCEPTION 'Coverage records are append-only' USING ERRCODE = 'restrict_violation';
END
$function$;
DROP TRIGGER IF EXISTS coverage_log_append_only ON :"schema".coverage_log;
CREATE TRIGGER coverage_log_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON :"schema".coverage_log
    FOR EACH STATEMENT EXECUTE FUNCTION :"schema".protect_coverage_log();

-- A reviewed decision that a notice does not affect the published data. An administrator adds it after approval.
-- To reverse a decision, add a 'reinstated' row. Reports, amendments, and transition reports cannot be dismissed.
CREATE TABLE IF NOT EXISTS :"schema".coverage_exceptions (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    accession text NOT NULL CHECK (accession ~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'),
    cik text NOT NULL CHECK (cik ~ '^[0-9]{10}$'),
    form_type text NOT NULL CHECK (form_type ~ '^(8-K|NT 10-[KQ])(/A)?$'),
    filed_on date NOT NULL,
    decision text NOT NULL CHECK (decision IN ('dismissed', 'reinstated')),
    reviewer text NOT NULL CHECK (btrim(reviewer) <> ''),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
DROP TRIGGER IF EXISTS coverage_exceptions_append_only ON :"schema".coverage_exceptions;
CREATE TRIGGER coverage_exceptions_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON :"schema".coverage_exceptions
    FOR EACH STATEMENT EXECUTE FUNCTION :"schema".protect_coverage_log();

-- The only write path. It checks the serving snapshot, the check run, the roster, and the interval under one lock.
CREATE OR REPLACE FUNCTION :"schema".record_coverage(
    p_version text, p_snapshot_id text, p_run_id text, p_outcome text, p_previous date,
    p_verified_through date, p_issuers text[], p_evidence_sha256 text, p_findings jsonb
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, :"schema", pg_temp AS $function$
DECLARE
    release record;
    entry jsonb;
    source jsonb;
    saved record;
    current_day date;
    checked timestamptz;
    latest_complete date;
    result bigint;
BEGIN
    SELECT catalog, refresh_status INTO STRICT release FROM state WHERE singleton FOR UPDATE;

    SELECT * INTO saved FROM coverage_log WHERE snapshot_id = p_snapshot_id AND run_id = p_run_id;
    IF FOUND THEN
        IF (saved.version, saved.outcome, saved.verified_through, saved.issuers, saved.evidence_sha256, saved.findings)
            IS DISTINCT FROM (p_version, p_outcome, p_verified_through, p_issuers, p_evidence_sha256, p_findings) THEN
            RAISE EXCEPTION 'This check run already has a different coverage record';
        END IF;
        RETURN saved.sequence;
    END IF;

    entry := release.catalog->'versions'->-1;
    IF release.catalog->>'active_version' IS DISTINCT FROM p_version
        OR entry->>'version' IS DISTINCT FROM p_version OR entry->>'snapshot_id' IS DISTINCT FROM p_snapshot_id THEN
        RAISE EXCEPTION 'The active snapshot changed or is rolled back';
    END IF;
    source := release.refresh_status->'sources';
    IF source->>'run_id' IS DISTINCT FROM p_run_id OR source->>'active_version' IS DISTINCT FROM p_version
        OR COALESCE(source->>'result', '') NOT IN ('ok', 'review_required') THEN
        RAISE EXCEPTION 'The source check is stale, running, or failed';
    END IF;
    IF (entry->'row_counts'->>'issuers')::integer IS DISTINCT FROM cardinality(p_issuers)
        OR (source->>'sec_issuers_checked')::integer IS DISTINCT FROM cardinality(p_issuers)
        OR cardinality(p_issuers) <> (SELECT count(DISTINCT cik) FROM unnest(p_issuers) AS cik) THEN
        RAISE EXCEPTION 'The coverage roster does not match the serving snapshot';
    END IF;

    SELECT log.verified_through INTO current_day FROM coverage_log AS log
    WHERE log.snapshot_id = p_snapshot_id ORDER BY log.sequence DESC LIMIT 1;
    current_day := COALESCE(current_day, (entry->>'sec_filing_cutoff')::date);
    IF p_previous IS DISTINCT FROM current_day THEN
        RAISE EXCEPTION 'Coverage changed after this check was evaluated';
    END IF;

    -- A New York day is complete at 06:00 the next morning, measured from the start of the check.
    checked := (source->>'started_at')::timestamptz;
    latest_complete := ((checked AT TIME ZONE 'America/New_York') - interval '6 hours')::date - 1;
    IF p_verified_through IS NULL OR p_outcome IS NULL
        OR (p_outcome = 'extended' AND (p_verified_through <= current_day OR p_verified_through > latest_complete))
        OR (p_outcome IN ('held', 'unchanged') AND p_verified_through <> current_day)
        OR (p_outcome = 'corrected' AND (p_verified_through >= current_day
            OR p_verified_through < (entry->>'sec_filing_cutoff')::date))
        OR (p_outcome IN ('held', 'corrected') AND COALESCE(jsonb_array_length(p_findings), 0) = 0) THEN
        RAISE EXCEPTION 'The coverage interval is not supported by this check';
    END IF;

    INSERT INTO coverage_log (version, snapshot_id, run_id, outcome, starts_on, verified_through, issuers,
                              checked_at, evidence_sha256, findings)
    VALUES (p_version, p_snapshot_id, p_run_id, p_outcome,
            CASE WHEN p_outcome = 'extended' THEN current_day + 1 END, p_verified_through, p_issuers,
            checked, p_evidence_sha256, p_findings)
    RETURNING sequence INTO result;
    RETURN result;
END
$function$;

REVOKE ALL ON TABLE :"schema".coverage_log FROM PUBLIC, :"reader", ftf_coverage_recorder;
REVOKE ALL ON FUNCTION :"schema".record_coverage(text, text, text, text, date, date, text[], text, jsonb) FROM PUBLIC;
REVOKE ALL ON FUNCTION :"schema".protect_coverage_log() FROM PUBLIC;
ALTER TABLE :"schema".coverage_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS ftf_coverage_read ON :"schema".coverage_log;
CREATE POLICY ftf_coverage_read ON :"schema".coverage_log FOR SELECT TO :"reader", ftf_coverage_recorder USING (true);
GRANT SELECT ON :"schema".coverage_log TO :"reader", ftf_coverage_recorder;

REVOKE ALL ON TABLE :"schema".coverage_exceptions FROM PUBLIC, :"reader", ftf_coverage_recorder;
ALTER TABLE :"schema".coverage_exceptions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS ftf_coverage_exceptions_read ON :"schema".coverage_exceptions;
CREATE POLICY ftf_coverage_exceptions_read ON :"schema".coverage_exceptions FOR SELECT TO ftf_coverage_recorder USING (true);
-- The reviewer and the reason stay private to administrators.
GRANT SELECT (sequence, accession, cik, form_type, filed_on, decision) ON :"schema".coverage_exceptions
    TO ftf_coverage_recorder;

GRANT USAGE ON SCHEMA :"schema" TO ftf_coverage_recorder;
GRANT SELECT (singleton, catalog, refresh_status) ON :"schema".state TO ftf_coverage_recorder;
DROP POLICY IF EXISTS ftf_coverage_recorder_read ON :"schema".state;
CREATE POLICY ftf_coverage_recorder_read ON :"schema".state FOR SELECT TO ftf_coverage_recorder USING (singleton);
GRANT EXECUTE ON FUNCTION :"schema".record_coverage(text, text, text, text, date, date, text[], text, jsonb)
    TO ftf_coverage_recorder;
COMMIT;
