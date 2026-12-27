-- Give a temporary login just enough access to rehearse a release on ftf_release_drill.
-- It can create its own database and change the rehearsal catalog. It has no access to the live catalog.
-- It stays off until an administrator sets a password. Requires hosted_coverage.sql and hosted_release.sql.
BEGIN;
DO $role$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ftf_update_rehearsal') THEN
        CREATE ROLE ftf_update_rehearsal NOLOGIN CREATEDB CONNECTION LIMIT 10;
    END IF;
END
$role$;
GRANT USAGE ON SCHEMA ftf_release_drill TO ftf_update_rehearsal;
GRANT SELECT, UPDATE (catalog, snapshots) ON ftf_release_drill.state TO ftf_update_rehearsal;
GRANT SELECT ON ftf_release_drill.coverage_log TO ftf_update_rehearsal;
GRANT INSERT ON ftf_release_drill.release_log TO ftf_update_rehearsal;
GRANT EXECUTE ON FUNCTION ftf_release_drill.snapshot_coverage(jsonb), ftf_release_drill.require_prepared_database(jsonb),
    ftf_release_drill.activate_release(text, text, text),
    ftf_release_drill.publish_release(text, text, jsonb, jsonb, text, boolean) TO ftf_update_rehearsal;
CREATE POLICY ftf_update_rehearsal_read ON ftf_release_drill.state FOR SELECT TO ftf_update_rehearsal USING (singleton);
CREATE POLICY ftf_update_rehearsal_write ON ftf_release_drill.state FOR UPDATE TO ftf_update_rehearsal
    USING (singleton) WITH CHECK (singleton);
CREATE POLICY ftf_update_rehearsal_coverage ON ftf_release_drill.coverage_log FOR SELECT TO ftf_update_rehearsal USING (true);
CREATE POLICY ftf_update_rehearsal_log ON ftf_release_drill.release_log FOR INSERT TO ftf_update_rehearsal WITH CHECK (true);
COMMIT;
