\set ON_ERROR_STOP on

DO $check$
DECLARE
    expected record;
    disclosure record;
    actual numeric;
    facts text[];
    quality text;
BEGIN
    IF (SELECT count(*) FROM core.issuers) <> 10
        OR (SELECT count(*) FROM core.filings) <> 268
        OR (SELECT count(*) FROM core.treasury_yield_observations) <> 5181
        OR (SELECT count(*) FROM core.reviewed_debt_notes) <> 8 THEN
        RAISE EXCEPTION 'Unexpected peer candidate or reference coverage';
    END IF;

    FOR expected IN SELECT * FROM (VALUES
        ('0000048898', 'hubb_as_reported', DATE '2026-02-12', DATE '2026-10-28',
         874700000, 280400000, 928000000, 1066900000, 322600000, 1872500000, 264600000, 334500000),
        ('0001699150', 'ir_as_reported', DATE '2026-02-17', DATE '2026-10-30',
         1220100000, 623300000, 1517100000, 1921300000, 647800000, 2064900000, 671600000, 1342700000),
        ('0001524472', 'xyl_as_reported', DATE '2026-02-25', DATE '2026-10-27',
         910000000, 242000000, 921000000, 1110000000, 331000000, 2201000000, 288000000, 708000000),
        ('0000030625', 'fls_as_reported', DATE '2026-02-17', DATE '2026-10-28',
         434957000, 126866000, 153658000, 1638006000, 144115000, 1237773000, 107053000, NULL)
    ) AS checks(cik, scope, fy_filed, q3_filed, fy_fcf, q3_fcf, ttm_fcf, working_capital,
                q3_cfo, q3_revenue, q3_income, q3_cash)
    LOOP
        IF (SELECT count(*) FROM core.filings WHERE cik = expected.cik AND accepted_at IS NOT NULL) <> 27 THEN
            RAISE EXCEPTION 'Peer filing inventory mismatch for %', expected.cik;
        END IF;
        IF (SELECT count(*) FROM core.reported_facts AS fact JOIN core.filings AS filing USING (accession)
            WHERE filing.cik = expected.cik AND fact.taxonomy = 'filing-statement-v1'
              AND fact.concept = 'operating_cash_flow') <> 27 THEN
            RAISE EXCEPTION 'Incomplete cash-flow coverage for %', expected.cik;
        END IF;
        IF EXISTS (
            SELECT FROM core.filings AS filing
            JOIN core.reported_facts AS fact USING (accession)
            JOIN raw.source_fetches AS capture ON capture.fetch_id = fact.source_fetch_id
            JOIN core.reporting_periods AS period ON period.period_id = filing.report_period_id
            WHERE filing.cik = expected.cik AND fact.taxonomy = 'filing-statement-v1'
              AND (capture.source_kind <> 'sec_filing' OR fact.period_end <> period.ends_on
                   OR fact.unit <> 'USD' OR fact.dimensions <> '{}'::jsonb OR fact.reported_decimals IS NULL
                   OR split_part(fact.source_locator, '#', 1) <> regexp_replace(filing.filing_url, '^.*/', '')
                   OR split_part(fact.source_locator, '#', 2) = '')
        ) THEN
            RAISE EXCEPTION 'Peer statement provenance mismatch for %', expected.cik;
        END IF;

        FOR disclosure IN
            SELECT filing.accession, filing.filed_on, period.ends_on, fact.period_start,
                   fact.reporting_basis, fact.scope_key
            FROM core.filings AS filing
            JOIN core.reporting_periods AS period ON period.period_id = filing.report_period_id
            JOIN core.reported_facts AS fact USING (accession)
            WHERE filing.cik = expected.cik AND fact.taxonomy = 'filing-statement-v1'
              AND fact.concept = 'operating_cash_flow'
        LOOP
            IF EXISTS (
                SELECT FROM analytics.pilot_balance_sheet(expected.cik, disclosure.ends_on,
                    'historical_balance_sheet', disclosure.filed_on - 1)
                WHERE value IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Balance sheet leaked before filing %', disclosure.accession;
            END IF;
            IF NOT EXISTS (
                SELECT FROM analytics.pilot_balance_sheet(expected.cik, disclosure.ends_on,
                    'historical_balance_sheet', disclosure.filed_on)
                WHERE metric = 'working_capital' AND status = 'available'
                  AND source_accessions = ARRAY[disclosure.accession]
            ) THEN
                RAISE EXCEPTION 'Working capital is missing at filing %', disclosure.accession;
            END IF;
            IF EXISTS (
                SELECT FROM analytics.pilot_facts(expected.cik, disclosure.period_start, disclosure.ends_on,
                    disclosure.reporting_basis, disclosure.scope_key, disclosure.filed_on - 1)
            ) OR (SELECT count(*) FROM analytics.pilot_facts(
                expected.cik, disclosure.period_start, disclosure.ends_on, disclosure.reporting_basis,
                disclosure.scope_key, disclosure.filed_on
            ) WHERE status = 'available' AND source_accessions = ARRAY[disclosure.accession]
              AND concept IN ('operating_cash_flow', 'cash_capex_outflow', 'revenue', 'net_income')) <> 4 THEN
                RAISE EXCEPTION 'Filing eligibility or cash-flow and income operands disagree for %', disclosure.accession;
            END IF;
        END LOOP;

        SELECT free_cash_flow INTO actual FROM analytics.historical_annual_cash_flow(
            expected.cik, 2025, 'consolidated', expected.scope, expected.fy_filed - 1
        );
        IF actual IS NOT NULL THEN
            RAISE EXCEPTION 'Annual FCF leaked before filing for %', expected.cik;
        END IF;
        SELECT free_cash_flow INTO actual FROM analytics.historical_annual_cash_flow(
            expected.cik, 2025, 'consolidated', expected.scope, expected.fy_filed
        );
        IF actual IS DISTINCT FROM expected.fy_fcf THEN
            RAISE EXCEPTION 'Annual FCF mismatch for %', expected.cik;
        END IF;
        SELECT free_cash_flow INTO actual FROM analytics.historical_quarter_cash_flow(
            expected.cik, 2026, 3, 'consolidated', expected.scope, expected.q3_filed - 1
        );
        IF actual IS NOT NULL THEN
            RAISE EXCEPTION 'Quarterly FCF leaked before filing for %', expected.cik;
        END IF;
        SELECT free_cash_flow, source_accessions INTO actual, facts FROM analytics.historical_quarter_cash_flow(
            expected.cik, 2026, 3, 'consolidated', expected.scope, expected.q3_filed
        );
        IF actual IS DISTINCT FROM expected.q3_fcf OR cardinality(facts) IS DISTINCT FROM 2 THEN
            RAISE EXCEPTION 'Standalone Q3 FCF or its two YTD accessions disagree for %', expected.cik;
        END IF;
        SELECT free_cash_flow INTO actual FROM analytics.historical_ttm_cash_flow(
            expected.cik, 2026, 3, 'consolidated', expected.scope, expected.q3_filed
        );
        IF actual IS DISTINCT FROM expected.ttm_fcf THEN
            RAISE EXCEPTION 'Trailing FCF mismatch for %', expected.cik;
        END IF;
        SELECT value INTO actual FROM analytics.pilot_balance_sheet(
            expected.cik, DATE '2026-09-30', 'historical_balance_sheet', expected.q3_filed
        ) WHERE metric = 'working_capital';
        IF actual IS DISTINCT FROM expected.working_capital THEN
            RAISE EXCEPTION 'Q3 working capital mismatch for %', expected.cik;
        END IF;
        SELECT value INTO actual FROM analytics.pilot_facts(
            expected.cik, NULL, DATE '2026-09-30', 'consolidated', 'historical_balance_sheet', expected.q3_filed
        ) WHERE concept = 'cash_and_equivalents';
        IF actual IS DISTINCT FROM expected.q3_cash THEN
            RAISE EXCEPTION 'Q3 cash scope mismatch for %', expected.cik;
        END IF;
        IF NOT EXISTS (
            SELECT FROM analytics.historical_cash_flow_ratios(
                expected.cik, 2026, 3, 'consolidated', expected.scope, 'quarter', expected.q3_filed
            )
            WHERE metric = 'fcf_margin' AND status = 'available'
              AND numerator = expected.q3_fcf AND denominator = expected.q3_revenue
        ) OR NOT EXISTS (
            SELECT FROM analytics.historical_cash_flow_ratios(
                expected.cik, 2026, 3, 'consolidated', expected.scope, 'quarter', expected.q3_filed
            )
            WHERE metric = 'cash_conversion' AND status = 'available'
              AND numerator = expected.q3_cfo AND denominator = expected.q3_income
        ) THEN
            RAISE EXCEPTION 'Q3 cash-flow ratio operands disagree for %', expected.cik;
        END IF;
    END LOOP;

    IF (SELECT count(*) FROM core.reported_facts AS fact JOIN core.filings AS filing USING (accession)
        WHERE filing.cik = '0000030625' AND fact.taxonomy = 'filing-statement-v1'
          AND fact.concept = 'cash_and_equivalents' AND filing.form_type = '10-Q') <> 0 THEN
        RAISE EXCEPTION 'Flowserve quarterly cash includes an unqualified observation';
    END IF;
    IF NOT EXISTS (
        SELECT FROM analytics.pilot_balance_sheet('0000030625', DATE '2026-09-30',
            'historical_balance_sheet', DATE '2026-10-28')
        WHERE metric = 'cash_ratio' AND status = 'missing_compatible_operands' AND value IS NULL
    ) THEN
        RAISE EXCEPTION 'Flowserve quarterly cash ratio must be unavailable';
    END IF;
    SELECT free_cash_flow, status INTO actual, quality FROM analytics.historical_quarter_cash_flow(
        '0000048898', 2024, 4, 'continuing_operations', 'hubb_continuing', DATE '2025-02-13'
    );
    IF actual IS NOT NULL OR quality = 'available' THEN
        RAISE EXCEPTION 'Hubbell Q4 mixed consolidated fiscal YTD and continuing-operations annual cash flow';
    END IF;
    SELECT free_cash_flow INTO actual FROM analytics.historical_annual_cash_flow(
        '0001699150', 2021, 'continuing_operations', 'ir_continuing', NULL
    );
    IF actual IS DISTINCT FROM 563700000 THEN
        RAISE EXCEPTION 'Ingersoll Rand 2021 continuing-operations FCF mismatch';
    END IF;
END;
$check$;
