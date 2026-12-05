\set ON_ERROR_STOP on
BEGIN;

INSERT INTO analyst."user" ("id", "name", "email", "emailVerified")
VALUES ('research-one', 'One', 'research-one@example.test', false),
       ('research-two', 'Two', 'research-two@example.test', false);

SET LOCAL ROLE ftf_analyst_app;
SELECT set_config('filing.analyst_id', 'research-one', true);
INSERT INTO analyst.watchlist (owner_id, name, ciks)
VALUES ('research-one', 'Private issuers', ARRAY['0000091142']);

INSERT INTO analyst.saved_comparison
    (owner_id, name, ciks, dataset_version, methodology_version, filing_cutoff, period_end, duration, metric)
VALUES
    ('research-one', 'Private comparison', ARRAY['0000091142', '0000049826'], 'v0006',
     repeat('a', 64), '2026-11-19', '2026-09-30', 'quarter', 'free_cash_flow');

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM analyst.watchlist WHERE name = 'Private issuers')
       OR NOT EXISTS (SELECT FROM analyst.saved_comparison WHERE name = 'Private comparison') THEN
        RAISE EXCEPTION 'Owner cannot read back their data';
    END IF;
END $$;

SELECT set_config('filing.analyst_id', 'research-two', true);
DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.watchlist) OR EXISTS (SELECT FROM analyst.saved_comparison) THEN
        RAISE EXCEPTION 'A different owner can read saved research';
    END IF;
    UPDATE analyst.watchlist SET name = 'Changed' WHERE owner_id = 'research-one';
    IF FOUND THEN RAISE EXCEPTION 'A different owner can edit a watchlist'; END IF;
    DELETE FROM analyst.watchlist WHERE owner_id = 'research-one';
    IF FOUND THEN RAISE EXCEPTION 'A different owner can delete a watchlist'; END IF;
    DELETE FROM analyst.saved_comparison WHERE owner_id = 'research-one';
    IF FOUND THEN RAISE EXCEPTION 'A different owner can delete a comparison'; END IF;
    BEGIN
        INSERT INTO analyst.watchlist (owner_id, name, ciks)
        VALUES ('research-one', 'Wrong owner', ARRAY['0000091142']);
        RAISE EXCEPTION 'A different owner can insert a watchlist';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
END $$;

SELECT set_config('filing.analyst_id', '', true);
DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.watchlist) OR EXISTS (SELECT FROM analyst.saved_comparison) THEN
        RAISE EXCEPTION 'A missing owner can read saved research';
    END IF;
END $$;

ROLLBACK;
