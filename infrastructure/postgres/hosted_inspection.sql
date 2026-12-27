-- Read-only facts to confirm before a hosted rehearsal. Run in the Supabase SQL Editor.
-- Returns names, dates, and sizes. It reads no passwords, financial data, or accounts.
WITH facts (position, item, value) AS (
    SELECT 1, 'signed in as', current_user || ' on PostgreSQL ' || current_setting('server_version')
    UNION ALL
    SELECT 2, 'table ' || n.nspname || '.' || c.relname, 'owner ' || pg_get_userbyid(c.relowner)
        || ', this login is ' || CASE WHEN pg_has_role(c.relowner, 'USAGE') THEN 'able' ELSE 'NOT able' END || ' to change it'
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname IN ('ftf_release', 'ftf_release_drill') AND c.relkind = 'r'
    UNION ALL
    SELECT 3, 'access to ' || table_schema || '.' || table_name, string_agg(DISTINCT grantee || ' ' || privilege_type, ', ')
    FROM information_schema.role_column_grants
    WHERE table_schema IN ('ftf_release', 'ftf_release_drill') AND grantee LIKE 'ftf%'
    GROUP BY table_schema, table_name
    UNION ALL
    -- The inner query runs only where this login may read the table.
    SELECT 4, 'catalog ' || s, CASE
        WHEN to_regclass(s || '.state') IS NULL THEN 'missing'
        WHEN NOT has_table_privilege(to_regclass(s || '.state'), 'SELECT') THEN 'not readable by this login'
        ELSE (xpath('//v/text()', query_to_xml(format($q$
            SELECT 'active ' || (catalog->>'active_version') || ', versions '
                || (SELECT string_agg(e->>'version', ' ') FROM jsonb_array_elements(catalog->'versions') e)
                || ', last check ' || coalesce(refresh_status#>>'{sources,result}', 'none') || ' at '
                || coalesce(refresh_status#>>'{sources,finished_at}', 'unknown')
                || ', newer filings ' || coalesce(refresh_status#>>'{sources,new_sec_filings}', 'unknown')
                || ', newest Treasury day ' || coalesce(refresh_status#>>'{sources,treasury_latest}', 'unknown') AS v
            FROM %s.state WHERE singleton$q$, s), true, false, '')))[1]::text END
    FROM unnest(ARRAY['ftf_release', 'ftf_release_drill']) AS s
    UNION ALL
    SELECT 5, 'role ' || rolname, CASE WHEN rolcanlogin THEN 'can sign in' ELSE 'cannot sign in' END
        || ', expires ' || coalesce(rolvaliduntil::text, 'never')
    FROM pg_roles WHERE rolname LIKE 'ftf%'
    UNION ALL
    SELECT 6, 'database ' || datname, CASE WHEN has_database_privilege(datname, 'CONNECT')
        THEN pg_size_pretty(pg_database_size(datname)) ELSE 'size not readable' END
    FROM pg_database WHERE NOT datistemplate
    UNION ALL
    SELECT 7, 'all readable databases', pg_size_pretty(sum(pg_database_size(datname)))
    FROM pg_database WHERE has_database_privilege(datname, 'CONNECT')
)
SELECT item, value FROM facts ORDER BY position, item;
