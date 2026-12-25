\set ON_ERROR_STOP on
BEGIN;

INSERT INTO analyst.pilot_admission(email, expires_at) VALUES
    ('verification-a@gmail.com', now() + interval '1 day'),
    ('verification-b@gmail.com', now() + interval '1 day');

SET LOCAL ROLE ftf_analyst_app;
INSERT INTO analyst."user" ("id", "name", "email", "emailVerified") VALUES
    ('pilot-test-a', 'Analyst', 'verification-a@gmail.com', true),
    ('pilot-test-b', 'Analyst', 'verification-b@gmail.com', true);

INSERT INTO analyst."account" ("id", "accountId", "providerId", "userId") VALUES
    ('pilot-test-account-a', 'pilot-test-subject-a', 'google', 'pilot-test-a'),
    ('pilot-test-account-b', 'pilot-test-subject-b', 'google', 'pilot-test-b');

DO $$
BEGIN
    IF (SELECT count(*) FROM analyst.pilot_admission WHERE owner_id IN ('pilot-test-a', 'pilot-test-b')) <> 2 THEN
        RAISE EXCEPTION 'Both enrolled identities must bind to their own admission';
    END IF;
    BEGIN
        INSERT INTO analyst."account" ("id", "accountId", "providerId", "userId")
        VALUES ('pilot-test-repeat', 'pilot-test-repeat', 'google', 'pilot-test-a');
        RAISE EXCEPTION 'A second Google subject consumed a used admission';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
    BEGIN
        INSERT INTO analyst."user" ("id", "name", "email", "emailVerified")
        VALUES ('pilot-uninvited', 'Analyst', 'pilot-uninvited@gmail.com', true);
        INSERT INTO analyst."account" ("id", "accountId", "providerId", "userId")
        VALUES ('pilot-uninvited', 'pilot-uninvited', 'google', 'pilot-uninvited');
        RAISE EXCEPTION 'A verified but uninvited account enrolled';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
    BEGIN
        INSERT INTO analyst."account" ("id", "accountId", "providerId", "userId", "idToken")
        VALUES ('pilot-test-token', 'pilot-test-token', 'google', 'pilot-test-a', 'synthetic-only');
        RAISE EXCEPTION 'OAuth token storage was allowed';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE '%pilot_google_account_without_tokens%' THEN RAISE; END IF;
    END;
END $$;

SELECT set_config('filing.analyst_id', 'pilot-test-a', true);
INSERT INTO analyst.personal_workspace(owner_id, name) VALUES ('pilot-test-a', 'Workspace A');
SELECT set_config('filing.analyst_id', 'pilot-test-b', true);
INSERT INTO analyst.personal_workspace(owner_id, name) VALUES ('pilot-test-b', 'Workspace B');

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM analyst.personal_workspace WHERE owner_id = 'pilot-test-a') THEN
        RAISE EXCEPTION 'Account B read workspace A';
    END IF;
    UPDATE analyst.personal_workspace SET name = 'Wrong owner' WHERE owner_id = 'pilot-test-a';
    IF FOUND THEN RAISE EXCEPTION 'Account B wrote workspace A'; END IF;
END $$;

RESET ROLE;
UPDATE analyst.pilot_admission SET revoked_at = now() WHERE owner_id = 'pilot-test-a';
DO $$
BEGIN
    IF (SELECT count(*) FROM analyst.pilot_admission
        WHERE owner_id IN ('pilot-test-a', 'pilot-test-b') AND revoked_at IS NULL AND expires_at > now()) <> 1 THEN
        RAISE EXCEPTION 'Revoking account A should leave only B active';
    END IF;
END $$;
DELETE FROM analyst."user" WHERE "id" = 'pilot-test-a';
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM analyst.pilot_admission WHERE email = 'verification-a@gmail.com')
       OR EXISTS (SELECT 1 FROM analyst.personal_workspace WHERE owner_id = 'pilot-test-a') THEN
        RAISE EXCEPTION 'Deleted owner retained admission or workspace data';
    END IF;
END $$;
ROLLBACK;
