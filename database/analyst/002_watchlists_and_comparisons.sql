\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE analyst.watchlist (
    owner_id text NOT NULL REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80 AND btrim(name) <> ''),
    ciks text[] NOT NULL CHECK (
        cardinality(ciks) BETWEEN 1 AND 12 AND
        array_to_string(ciks, ',', '-') ~ '^[0-9]{10}(,[0-9]{10})*$'
    ),
    PRIMARY KEY (owner_id, id)
);

CREATE TABLE analyst.saved_comparison (
    owner_id text NOT NULL REFERENCES analyst."user" ("id") ON DELETE CASCADE,
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80 AND btrim(name) <> ''),
    ciks text[] NOT NULL CHECK (
        cardinality(ciks) BETWEEN 2 AND 12 AND
        array_to_string(ciks, ',', '-') ~ '^[0-9]{10}(,[0-9]{10})*$'
    ),
    dataset_version text NOT NULL CHECK (dataset_version ~ '^v[0-9]{4,8}$'),
    methodology_version text NOT NULL CHECK (methodology_version ~ '^[a-f0-9]{64}$'),
    filing_cutoff date NOT NULL,
    period_end date NOT NULL CHECK (period_end <= filing_cutoff),
    duration text NOT NULL CHECK (duration IN ('quarter', 'annual', 'ttm')),
    metric text NOT NULL CHECK (metric IN ('free_cash_flow', 'working_capital', 'current_ratio')),
    PRIMARY KEY (owner_id, id)
);

ALTER TABLE analyst.watchlist ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyst.watchlist FORCE ROW LEVEL SECURITY;
CREATE POLICY watchlist_owner ON analyst.watchlist TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

ALTER TABLE analyst.saved_comparison ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyst.saved_comparison FORCE ROW LEVEL SECURITY;
CREATE POLICY comparison_owner ON analyst.saved_comparison TO ftf_analyst_app
    USING (owner_id = nullif(current_setting('filing.analyst_id', true), ''))
    WITH CHECK (owner_id = nullif(current_setting('filing.analyst_id', true), ''));

REVOKE ALL ON analyst.watchlist, analyst.saved_comparison FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE (name, ciks), DELETE ON analyst.watchlist TO ftf_analyst_app;
GRANT SELECT, INSERT, DELETE ON analyst.saved_comparison TO ftf_analyst_app;

COMMIT;
