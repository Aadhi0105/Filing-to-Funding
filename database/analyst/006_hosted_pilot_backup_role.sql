\set ON_ERROR_STOP on
BEGIN;

-- Run only against the separate analyst pilot database.
CREATE ROLE ftf_analyst_backup NOLOGIN NOINHERIT NOBYPASSRLS;
GRANT USAGE ON SCHEMA analyst TO ftf_analyst_backup;
GRANT SELECT ON analyst."user", analyst."account", analyst.pilot_admission,
    analyst.personal_workspace, analyst.watchlist, analyst.saved_comparison,
    analyst.saved_funding, analyst.alert_subscription, analyst.research_alert
    TO ftf_analyst_backup;

CREATE POLICY backup_read ON analyst.personal_workspace FOR SELECT TO ftf_analyst_backup USING (true);
CREATE POLICY backup_read ON analyst.watchlist FOR SELECT TO ftf_analyst_backup USING (true);
CREATE POLICY backup_read ON analyst.saved_comparison FOR SELECT TO ftf_analyst_backup USING (true);
CREATE POLICY backup_read ON analyst.saved_funding FOR SELECT TO ftf_analyst_backup USING (true);
CREATE POLICY backup_read ON analyst.alert_subscription FOR SELECT TO ftf_analyst_backup USING (true);
CREATE POLICY backup_read ON analyst.research_alert FOR SELECT TO ftf_analyst_backup USING (true);

COMMIT;
