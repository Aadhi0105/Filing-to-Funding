\set ON_ERROR_STOP on
BEGIN;

INSERT INTO analyst."user" ("id", "name", "email", "emailVerified")
VALUES ('funding-alert-one', 'One', 'funding-alert-one@example.test', false),
       ('funding-alert-two', 'Two', 'funding-alert-two@example.test', false);

SET LOCAL ROLE ftf_analyst_app;
SELECT set_config('filing.analyst_id', 'funding-alert-one', true);
INSERT INTO analyst.watchlist (owner_id, id, name, ciks)
VALUES ('funding-alert-one', '00000000-0000-0000-0000-000000000194', 'Alert issuers', ARRAY['0000091142']);
INSERT INTO analyst.saved_funding (owner_id, name, snapshot_id, request, result)
VALUES ('funding-alert-one', 'Private financing', repeat('a', 64), '{}', '{}');
INSERT INTO analyst.alert_subscription (owner_id, watchlist_id, filings, metrics, cursor_version, cursor_snapshot_id)
VALUES ('funding-alert-one', '00000000-0000-0000-0000-000000000194', true, true, 'v0006', repeat('a', 64));
INSERT INTO analyst.research_alert (owner_id, event_key, from_version, to_version, payload)
VALUES ('funding-alert-one', 'filing:fixture', 'v0006', 'v0007', '{}');
INSERT INTO analyst.research_alert (owner_id, event_key, from_version, to_version, payload)
VALUES ('funding-alert-one', 'filing:fixture', 'v0006', 'v0007', '{}')
ON CONFLICT (owner_id, event_key) DO NOTHING;

DO $$
BEGIN
    IF (SELECT count(*) FROM analyst.research_alert WHERE event_key = 'filing:fixture') <> 1 THEN
        RAISE EXCEPTION 'Alert should be visible once to its owner';
    END IF;
END $$;

SELECT set_config('filing.analyst_id', 'funding-alert-two', true);
DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.saved_funding) OR EXISTS (SELECT FROM analyst.alert_subscription)
       OR EXISTS (SELECT FROM analyst.research_alert) THEN
        RAISE EXCEPTION 'A different owner sees private funding or alerts';
    END IF;
    UPDATE analyst.research_alert SET read_at = clock_timestamp() WHERE owner_id = 'funding-alert-one';
    IF FOUND THEN RAISE EXCEPTION 'A different owner can mark private alerts read'; END IF;
    DELETE FROM analyst.saved_funding WHERE owner_id = 'funding-alert-one';
    IF FOUND THEN RAISE EXCEPTION 'A different owner can remove a saved scenario'; END IF;
END $$;

SELECT set_config('filing.analyst_id', '', true);
DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.saved_funding) OR EXISTS (SELECT FROM analyst.alert_subscription)
       OR EXISTS (SELECT FROM analyst.research_alert) THEN
        RAISE EXCEPTION 'A missing owner sees private funding or alerts';
    END IF;
END $$;

ROLLBACK;
