METRICS_DDL = r"""
-- 1) Create a month calendar from min to max event_month
CREATE OR REPLACE VIEW v_calendar_month AS
WITH bounds AS (
    SELECT MIN(event_month) AS min_m, MAX(event_month) AS max_m
    FROM fact_subscription_event
),
series AS (
    -- UNNEST the generate_series output so each month timestamp is a separate row.
    -- UNNEST returns a column; give it an explicit column name so it's a scalar TIMESTAMP
    SELECT t.month_ts
    FROM bounds, UNNEST(generate_series(min_m, max_m, INTERVAL 1 MONTH)) AS t(month_ts)
)
SELECT CAST(month_ts AS DATE) AS month
FROM series
ORDER BY 1;

-- 2) Aggregate net MRR delta per customer per month
CREATE OR REPLACE VIEW v_customer_mrr_delta_month AS
SELECT
    customer_id,
    event_month AS MONTH,
    SUM(mrr_delta) AS net_mrr_delta
FROM fact_subscription_event
GROUP BY 1,2;

-- 3) Build customer-month MRR by cumulatively summing deltas over months
--    This gives the "ending MRR" for each customer at the end of each month.
CREATE OR REPLACE VIEW v_customer_mrr_month AS
WITH customer_list AS (
    SELECT DISTINCT customer_id FROM dim_customer
),
calendar AS (
    SELECT month FROM v_calendar_month
),
grid AS (
    SELECT c.customer_id, cal.month
    FROM customer_list c
    CROSS JOIN calendar cal
),
deltas AS (
    SELECT 
      g.customer_id,
      g.month,
      COALESCE(d.net_mrr_delta, 0) AS net_mrr_delta
    FROM grid g
    LEFT JOIN v_customer_mrr_delta_month d
      ON g.customer_id = d.customer_id AND g.month = d.month
),
mrr AS (
    SELECT
        customer_id,
        month,
        SUM(net_mrr_delta) OVER (
            PARTITION BY customer_id
            ORDER BY month
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS mrr
    FROM deltas
)
SELECT * FROM mrr;


-- 4) Monthly MRR time series (total end-of-month MRR)
CREATE OR REPLACE VIEW v_mrr_month AS
SELECT
    month,
    SUM(mrr) AS end_mrr
FROM v_customer_mrr_month
GROUP BY 1
ORDER BY 1;


-- 5) Monthly MRR bridge components + start/end reconciliation
CREATE OR REPLACE VIEW v_mrr_bridge_month AS
WITH comps AS (
    SELECT
        event_month AS month,
        SUM(CASE WHEN event_type IN ('new', 'reactivation') THEN mrr_delta ELSE 0 END) AS new_mrr,
        SUM(CASE WHEN event_type = 'upgrade' THEN mrr_delta ELSE 0 END) AS expansion_mrr,
        SUM(CASE WHEN event_type = 'downgrade' THEN mrr_delta ELSE 0 END) AS contraction_mrr,
        SUM(CASE WHEN event_type = 'cancel' THEN -mrr_delta ELSE 0 END) AS churn_mrr_positive, -- make churn positive for bridge readability
        SUM(mrr_delta) AS net_mrr_change
    FROM fact_subscription_event
    GROUP BY 1
),
mrr AS (
    SELECT month, end_mrr FROM v_mrr_month
),
bridge AS (
    SELECT
        c.month,
        LAG(m.end_mrr) OVER (ORDER BY c.month) AS start_mrr,
        m.end_mrr AS end_mrr,
        c.new_mrr,
        c.expansion_mrr,
        ABS(c.contraction_mrr) AS contraction_mrr_positive,
        c.churn_mrr_positive,
        c.net_mrr_change
    FROM comps c
    JOIN mrr m using (month)
)
SELECT 
    month,
    COALESCE(start_mrr, 0) AS start_mrr,
    end_mrr,
    new_mrr,
    expansion_mrr,
    contraction_mrr_positive AS contraction_mrr,
    churn_mrr_positive AS churn_mrr,
    -- reconciliation check:
    (COALESCE(start_mrr, 0) + new_mrr + expansion_mrr - contraction_mrr_positive - churn_mrr_positive) AS end_mrr_reconciled,
    (end_mrr - (COALESCE(start_mrr, 0) + new_mrr + expansion_mrr - contraction_mrr_positive - churn_mrr_positive)) AS reconcile_diff
    FROM bridge
    ORDER BY month;
    
    
-- 6) Logo churn per month:
--    customer active at the end of prior month AND not active at end of current month
CREATE OR REPLACE VIEW v_logo_churn_month AS
WITH mrr AS (
SELECT customer_id, month, mrr
FROM v_customer_mrr_month
),
pairs AS(
SELECT 
    cur.month,
    cur.customer_id,
    prev.mrr AS prev_mrr,
        cur.mrr AS cur_mrr
    FROM mrr cur
    LEFT JOIN mrr prev
        ON prev.customer_id = cur.customer_id
        AND prev.month = (cur.month - INTERVAL 1 MONTH):: DATE
)
SELECT 
    month,
    COUNT (*) FILTER (WHERE prev_mrr > 0) AS active_prev_month,
    COUNT (*) FILTER (WHERE prev_mrr > 0 AND cur_mrr = 0) AS logos_churned,
    CASE
        WHEN COUNT (*) FILTER (WHERE prev_mrr > 0) = 0 THEN NULL
        ELSE 1.0 * COUNT(*) FILTER (WHERE prev_mrr > 0 AND cur_mrr = 0)
            / COUNT (*) FILTER (WHERE prev_mrr > 0)
    END AS logo_churn_rate
FROM pairs
GROUP BY 1
ORDER BY 1;


-- 7) Revenue churn per month (gross revenue churn rate):
--    churn_mrr / start_mrr
CREATE OR REPLACE VIEW v_revenue_churn_month AS
SELECT
    month,
    start_mrr,
    churn_mrr,
    CASE WHEN start_mrr = 0 THEN NULL ELSE 1.0 * churn_mrr / start_mrr END AS gross_rev_churn_rate
FROM v_mrr_bridge_month
ORDER BY 1;


-- 8) Net Revenue Retention (NRR) per month:
--    NRR = (starting cohort MRR this month, excluding new/reactivations) / (starting cohort MRR at start)
--    We implement this by considering only customers with prev_mrr > 0 (existing base),
--    and measuring their revenue this month vs last month.
CREATE OR REPLACE VIEW v_nrr_month AS
WITH mrr AS (
    SELECT customer_id, month, mrr
    FROM v_customer_mrr_month
),
pairs AS (
    SELECT
        cur.month,
        cur.customer_id,
        prev.mrr AS prev_mrr,
        cur.mrr AS cur_mrr
    FROM mrr cur
    LEFT JOIN mrr prev
        ON prev.customer_id = cur.customer_id
     AND prev.month = (cur.month - INTERVAL 1 MONTH)::DATE
),
base AS (
    SELECT *
    FROM pairs
    WHERE prev_mrr > 0
)
SELECT
    month,
    SUM(prev_mrr) AS base_mrr_start,
    SUM(cur_mrr) AS base_mrr_end,
    CASE
        WHEN SUM(prev_mrr) = 0 THEN NULL
        ELSE 1.0 * SUM(cur_mrr) / SUM(prev_mrr)
    END AS nrr
FROM base
GROUP BY 1
ORDER BY 1;
"""