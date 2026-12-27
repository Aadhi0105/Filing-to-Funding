-- Give a temporary login just enough access to publish or roll back a reviewed release on the live catalog.
-- It can create its own database and change the published versions. It cannot change source checks or coverage records.
-- It stays off until an administrator sets a password. Requires hosted_coverage.sql and hosted_release.sql on ftf_release.
BEGIN;
DO $role$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ftf_update_release') THEN
        CREATE ROLE ftf_update_release NOLOGIN CREATEDB CONNECTION LIMIT 10;
    END IF;
END
$role$;
GRANT USAGE ON SCHEMA ftf_release TO ftf_update_release;
GRANT SELECT, UPDATE (catalog, snapshots) ON ftf_release.state TO ftf_update_release;
GRANT SELECT ON ftf_release.coverage_log TO ftf_update_release;
GRANT INSERT ON ftf_release.release_log TO ftf_update_release;
GRANT EXECUTE ON FUNCTION ftf_release.snapshot_coverage(jsonb), ftf_release.require_prepared_database(jsonb),
    ftf_release.activate_release(text, text, text),
    ftf_release.publish_release(text, text, jsonb, jsonb, text, boolean) TO ftf_update_release;
CREATE POLICY ftf_update_release_read ON ftf_release.state FOR SELECT TO ftf_update_release USING (singleton);
CREATE POLICY ftf_update_release_write ON ftf_release.state FOR UPDATE TO ftf_update_release
    USING (singleton) WITH CHECK (singleton);
CREATE POLICY ftf_update_release_coverage ON ftf_release.coverage_log FOR SELECT TO ftf_update_release USING (true);
CREATE POLICY ftf_update_release_log ON ftf_release.release_log FOR INSERT TO ftf_update_release WITH CHECK (true);
COMMIT;
