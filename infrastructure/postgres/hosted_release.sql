\set ON_ERROR_STOP on
-- Pass -v schema=ftf_release_drill for a rehearsal, or ftf_release after separate approval.
-- Requires hosted_catalog.sql, or hosted_rollback_drill.sql for the rehearsal schema.
-- No role receives these functions. An administrator runs them after a reviewed approval.
BEGIN;
CREATE TABLE IF NOT EXISTS :"schema".release_log (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    action text NOT NULL CHECK (action IN ('published', 'activated')),
    previous_version text NOT NULL,
    previous_snapshot_id text NOT NULL,
    -- The filing date readers saw before the change, and the coverage record behind it when there was one.
    previous_verified_through date NOT NULL,
    previous_coverage_sequence bigint,
    version text NOT NULL,
    snapshot_id text NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    recorded_by text NOT NULL DEFAULT session_user,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE OR REPLACE FUNCTION :"schema".protect_release_log() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $function$
BEGIN
    RAISE EXCEPTION 'Release records are append-only' USING ERRCODE = 'restrict_violation';
END
$function$;
DROP TRIGGER IF EXISTS release_log_append_only ON :"schema".release_log;
CREATE TRIGGER release_log_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON :"schema".release_log
    FOR EACH STATEMENT EXECUTE FUNCTION :"schema".protect_release_log();

-- The filing date readers see for a snapshot. Coverage belongs to one snapshot and is never borrowed.
CREATE OR REPLACE FUNCTION :"schema".snapshot_coverage(p_entry jsonb, OUT verified_through date, OUT coverage_sequence bigint)
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, :"schema", pg_temp AS $function$
BEGIN
    IF to_regclass('coverage_log') IS NOT NULL THEN
        SELECT log.verified_through, log.sequence INTO verified_through, coverage_sequence FROM coverage_log AS log
        WHERE log.snapshot_id = p_entry->>'snapshot_id' ORDER BY log.sequence DESC LIMIT 1;
    END IF;
    verified_through := COALESCE(verified_through, (p_entry->>'sec_filing_cutoff')::date);
END
$function$;

CREATE OR REPLACE FUNCTION :"schema".require_prepared_database(p_entry jsonb) RETURNS void
LANGUAGE plpgsql STABLE SET search_path = pg_catalog AS $function$
DECLARE
    prepared text := format('ftf_api_%s_%s', p_entry->>'version', left(p_entry->>'snapshot_id', 12));
BEGIN
    IF NOT EXISTS (SELECT FROM pg_database WHERE datname = prepared)
        OR NOT has_database_privilege('ftf_phase2_reader', prepared, 'CONNECT') THEN
        RAISE EXCEPTION 'The prepared database % is missing or closed to the reader', prepared;
    END IF;
END
$function$;

-- Move the serving pointer to a version that is already in the history. Used for rollback and for restoring a release.
CREATE OR REPLACE FUNCTION :"schema".activate_release(p_expected_version text, p_version text, p_reason text)
RETURNS jsonb LANGUAGE plpgsql SET search_path = pg_catalog, :"schema", pg_temp AS $function$
DECLARE
    release jsonb;
    previous jsonb;
    target jsonb;
    seen record;
    next_seen record;
BEGIN
    SELECT catalog INTO STRICT release FROM state WHERE singleton FOR UPDATE;
    SELECT entry INTO previous FROM jsonb_array_elements(release->'versions') AS entry
    WHERE entry->>'version' = release->>'active_version';
    SELECT entry INTO target FROM jsonb_array_elements(release->'versions') AS entry WHERE entry->>'version' = p_version;
    IF target IS NULL THEN
        RAISE EXCEPTION 'Version % is not in the release history', p_version;
    END IF;
    SELECT * INTO next_seen FROM snapshot_coverage(target);
    IF release->>'active_version' = p_version THEN
        RETURN jsonb_build_object('outcome', 'already_active', 'version', p_version,
                                  'verified_through', next_seen.verified_through);
    END IF;
    IF release->>'active_version' IS DISTINCT FROM p_expected_version THEN
        RAISE EXCEPTION 'The serving release changed. Expected %, found %', p_expected_version, release->>'active_version';
    END IF;
    PERFORM require_prepared_database(target);
    SELECT * INTO seen FROM snapshot_coverage(previous);
    INSERT INTO release_log (action, previous_version, previous_snapshot_id, previous_verified_through,
                             previous_coverage_sequence, version, snapshot_id, reason)
    VALUES ('activated', previous->>'version', previous->>'snapshot_id', seen.verified_through,
            seen.coverage_sequence, p_version, target->>'snapshot_id', p_reason);
    UPDATE state SET catalog = jsonb_set(catalog, '{active_version}', to_jsonb(p_version)) WHERE singleton;
    RETURN jsonb_build_object('outcome', 'activated', 'version', p_version, 'previous_version', previous->>'version',
                              'verified_through', next_seen.verified_through);
END
$function$;

-- Add one reviewed version and serve it, only while the approved release is still serving.
CREATE OR REPLACE FUNCTION :"schema".publish_release(
    p_expected_version text, p_expected_snapshot_id text, p_entry jsonb, p_details jsonb, p_reason text,
    p_allow_earlier_coverage boolean DEFAULT false
) RETURNS jsonb LANGUAGE plpgsql SET search_path = pg_catalog, :"schema", pg_temp AS $function$
DECLARE
    release jsonb;
    previous jsonb;
    newest jsonb;
    saved jsonb;
    seen record;
    field text;
BEGIN
    SELECT catalog INTO STRICT release FROM state WHERE singleton FOR UPDATE;
    SELECT entry INTO previous FROM jsonb_array_elements(release->'versions') AS entry
    WHERE entry->>'version' = release->>'active_version';
    SELECT entry INTO saved FROM jsonb_array_elements(release->'versions') AS entry
    WHERE entry->>'snapshot_id' = p_entry->>'snapshot_id' OR entry->>'version' = p_entry->>'version';
    IF saved IS NOT NULL THEN
        IF saved = p_entry AND previous = saved THEN
            RETURN jsonb_build_object('outcome', 'already_active', 'version', saved->>'version');
        ELSIF saved = p_entry THEN
            RAISE EXCEPTION 'Version % was already published. Use activate_release after a new approval', saved->>'version';
        END IF;
        RAISE EXCEPTION 'The release history already has a different entry for this version or snapshot';
    END IF;
    IF (previous->>'version', previous->>'snapshot_id') IS DISTINCT FROM (p_expected_version, p_expected_snapshot_id) THEN
        RAISE EXCEPTION 'The serving release changed. Expected %, found %', p_expected_version, previous->>'version';
    END IF;
    -- Numbers come from the reviewed local catalog. A local version that was never hosted leaves a gap here.
    IF COALESCE(p_entry->>'version', '') !~ '^v[0-9]{4,8}$' OR EXISTS (
            SELECT FROM jsonb_array_elements(release->'versions') AS entry
            WHERE substr(entry->>'version', 2)::int >= substr(p_entry->>'version', 2)::int)
        OR COALESCE(p_entry->>'snapshot_id', '') !~ '^[a-f0-9]{64}$'
        OR COALESCE(p_details->>'methodology_sha256', '') !~ '^[a-f0-9]{64}$' THEN
        RAISE EXCEPTION 'The new release does not follow the published history';
    END IF;
    FOREACH field IN ARRAY ARRAY['snapshot_id', 'sec_filing_cutoff', 'treasury_window', 'row_counts'] LOOP
        IF p_entry->field IS NULL OR p_entry->field IS DISTINCT FROM p_details->field THEN
            RAISE EXCEPTION 'The release entry and its snapshot disagree on %', field;
        END IF;
    END LOOP;
    newest := release->'versions'->-1;
    IF (p_entry->>'sec_filing_cutoff')::date < (newest->>'sec_filing_cutoff')::date
        OR (p_entry->'treasury_window'->>1)::date < (newest->'treasury_window'->>1)::date THEN
        RAISE EXCEPTION 'The new release would move published coverage backwards';
    END IF;
    SELECT * INTO seen FROM snapshot_coverage(previous);
    IF seen.verified_through > (p_entry->>'sec_filing_cutoff')::date AND NOT p_allow_earlier_coverage THEN
        RAISE EXCEPTION 'Readers already see filings verified through %. Rebuild the candidate or approve the earlier date',
            seen.verified_through;
    END IF;
    PERFORM require_prepared_database(p_entry);
    INSERT INTO release_log (action, previous_version, previous_snapshot_id, previous_verified_through,
                             previous_coverage_sequence, version, snapshot_id, reason)
    VALUES ('published', previous->>'version', previous->>'snapshot_id', seen.verified_through,
            seen.coverage_sequence, p_entry->>'version', p_entry->>'snapshot_id', p_reason);
    UPDATE state SET
        catalog = jsonb_set(jsonb_set(catalog, '{versions}', (catalog->'versions') || jsonb_build_array(p_entry)),
                            '{active_version}', p_entry->'version'),
        snapshots = snapshots || jsonb_build_object(p_entry->>'snapshot_id', p_details)
    WHERE singleton;
    RETURN jsonb_build_object('outcome', 'published', 'version', p_entry->>'version',
                              'previous_version', previous->>'version', 'verified_through', p_entry->>'sec_filing_cutoff');
END
$function$;

REVOKE ALL ON TABLE :"schema".release_log FROM PUBLIC, ftf_phase2_reader;
ALTER TABLE :"schema".release_log ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON FUNCTION :"schema".protect_release_log(), :"schema".snapshot_coverage(jsonb),
    :"schema".require_prepared_database(jsonb), :"schema".activate_release(text, text, text),
    :"schema".publish_release(text, text, jsonb, jsonb, text, boolean) FROM PUBLIC, ftf_phase2_reader;
COMMIT;
