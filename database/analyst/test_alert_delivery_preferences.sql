\set ON_ERROR_STOP on
BEGIN;

INSERT INTO analyst."user" ("id", "name", "email", "emailVerified")
VALUES ('delivery-one', 'One', 'delivery-one@example.test', false),
       ('delivery-two', 'Two', 'delivery-two@example.test', false);

SET LOCAL ROLE ftf_analyst_app;
SELECT set_config('filing.analyst_id', 'delivery-one', true);
INSERT INTO analyst.watchlist(owner_id, id, name, ciks)
VALUES ('delivery-one', '00000000-0000-0000-0000-000000000143', 'Delivery fixtures', ARRAY['0000091142']);
INSERT INTO analyst.alert_subscription (owner_id, watchlist_id, filings, metrics, cursor_version, cursor_snapshot_id)
VALUES ('delivery-one', '00000000-0000-0000-0000-000000000143', true, true, 'v0103', repeat('a',64));

DO $$
BEGIN
    IF (SELECT delivery FROM analyst.alert_subscription) IS DISTINCT FROM 'on_open' THEN
        RAISE EXCEPTION 'A subscription must default to on-open checks';
    END IF;
    BEGIN
        UPDATE analyst.alert_subscription SET delivery = 'email';
        RAISE EXCEPTION 'The database accepted an unsupported channel';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
    UPDATE analyst.alert_subscription SET delivery = 'on_publish' WHERE owner_id = 'delivery-one';
    IF NOT EXISTS (SELECT FROM analyst.alert_subscription WHERE delivery = 'on_publish' AND cursor_version = 'v0103') THEN
        RAISE EXCEPTION 'The owner could not change delivery without moving the cursor';
    END IF;
END $$;

SELECT set_config('filing.analyst_id', 'delivery-two', true);
DO $$
BEGIN
    UPDATE analyst.alert_subscription SET delivery = 'on_open' WHERE owner_id = 'delivery-one';
    IF FOUND OR EXISTS (SELECT FROM analyst.alert_subscription WHERE owner_id = 'delivery-one') THEN
        RAISE EXCEPTION 'A different owner can read or change private delivery preferences';
    END IF;
END $$;

ROLLBACK;
