\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE analyst.alert_subscription (
    owner_id text PRIMARY KEY REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    watchlist_id uuid NOT NULL,
    filings boolean NOT NULL,
    metrics boolean NOT NULL,
    cursor_version text NOT NULL CHECK (cursor_version ~ '^v[0-9]{4,8}$'),
    cursor_snapshot_id text NOT NULL CHECK (cursor_snapshot_id ~ '^[a-f0-9]{64}$'),
    generation uuid NOT NULL DEFAULT gen_random_uuid(),
    FOREIGN KEY (owner_id, watchlist_id) REFERENCES analyst.watchlist (owner_id, id) ON DELETE CASCADE,
    CHECK (filings OR metrics)
);
CREATE TABLE analyst.research_alert (
    owner_id text NOT NULL REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    event_key text NOT NULL CHECK (char_length(event_key) BETWEEN 1 AND 128),
    from_version text NOT NULL CHECK (from_version ~ '^v[0-9]{4,8}$'),
    to_version text NOT NULL CHECK (to_version ~ '^v[0-9]{4,8}$'),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    read_at timestamptz,
    PRIMARY KEY (owner_id, event_key)
);
CREATE INDEX research_alert_inbox_idx ON analyst.research_alert (owner_id, created_at DESC, event_key);
CREATE INDEX research_alert_unread_idx ON analyst.research_alert (owner_id) WHERE read_at IS NULL;

ALTER TABLE analyst.alert_subscription ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyst.alert_subscription FORCE ROW LEVEL SECURITY;
CREATE POLICY alert_subscription_owner ON analyst.alert_subscription TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

ALTER TABLE analyst.research_alert ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyst.research_alert FORCE ROW LEVEL SECURITY;
CREATE POLICY research_alert_owner ON analyst.research_alert TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

REVOKE ALL ON analyst.alert_subscription, analyst.research_alert FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE (watchlist_id, filings, metrics, cursor_version, cursor_snapshot_id, generation), DELETE
    ON analyst.alert_subscription TO ftf_analyst_app;
GRANT SELECT, INSERT, UPDATE (read_at) ON analyst.research_alert TO ftf_analyst_app;

COMMIT;
