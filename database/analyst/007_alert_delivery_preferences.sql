\set ON_ERROR_STOP on
BEGIN;

ALTER TABLE analyst.alert_subscription
    ADD COLUMN delivery text NOT NULL DEFAULT 'on_open'
    CHECK (delivery IN ('on_open', 'on_publish'));
GRANT UPDATE (delivery) ON analyst.alert_subscription TO ftf_analyst_app;

COMMIT;
