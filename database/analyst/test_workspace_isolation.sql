\set ON_ERROR_STOP on
BEGIN;

INSERT INTO analyst."user" ("id", "name", "email", "emailVerified")
VALUES ('isolation-one', 'One', 'isolation-one@example.test', false),
       ('isolation-two', 'Two', 'isolation-two@example.test', false);

SET LOCAL ROLE ftf_analyst_app;
SELECT set_config('filing.analyst_id', 'isolation-one', true);
INSERT INTO analyst.personal_workspace VALUES ('isolation-one', 'One private');
SELECT set_config('filing.analyst_id', 'isolation-two', true);

DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.personal_workspace) THEN
        RAISE EXCEPTION 'A different owner can read a workspace';
    END IF;
    UPDATE analyst.personal_workspace SET name = 'Wrong owner' WHERE owner_id = 'isolation-one';
    IF FOUND THEN
        RAISE EXCEPTION 'A different owner can update a workspace';
    END IF;
    BEGIN
        INSERT INTO analyst.personal_workspace VALUES ('isolation-one', 'Wrong owner');
        RAISE EXCEPTION 'A different owner can insert a workspace';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
END $$;

INSERT INTO analyst.personal_workspace VALUES ('isolation-two', 'Two private');
SELECT set_config('filing.analyst_id', '', true);
DO $$
BEGIN
    IF EXISTS (SELECT FROM analyst.personal_workspace) THEN
        RAISE EXCEPTION 'A missing owner can read a workspace';
    END IF;
    IF has_schema_privilege('ftf_analyst_app', 'analyst', 'CREATE')
       OR has_table_privilege('ftf_analyst_app', 'analyst."user"', 'DELETE')
       OR has_table_privilege('ftf_analyst_app', 'analyst.personal_workspace', 'DELETE') THEN
        RAISE EXCEPTION 'The runtime role has administrative privileges';
    END IF;
END $$;

ROLLBACK;
