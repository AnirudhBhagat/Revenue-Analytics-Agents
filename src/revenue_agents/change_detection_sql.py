CHANGE_DETECTION_DDL = r"""
-- Driver contributions by slice for a given month come directly from events
-- because events are already categorized (new, upgrade, downgrade, cancel, reactivation).

-- 1) A general-purpose view that aggregates MRR deltas by month + slice + event_type
CREATE OR REPLACE VIEW v_driver_event_contrib AS
SELECT
    event_month AS month,
    event_type,
    segment,
    channel,
    region,
    plan,
    SUM(mrr_delta) AS mrr_delta
FROM fact_subscription_event
GROUP BY 1,2,3,4,5,6;

-- 2) Driver view specifically for churn impact (positive churn dollars)
CREATE OR REPLACE VIEW v_driver_churn_contrib AS
SELECT
    month,
    segment,
    channel,
    region,
    plan,
    SUM(CASE WHEN event_type = 'cancel' THEN -mrr_delta ELSE 0 END) AS churn_mrr
FROM v_driver_event_contrib
GROUP BY 1,2,3,4,5;

-- 3) Driver view for expansion and contraction (positive magnitudes)
CREATE OR REPLACE VIEW v_driver_expansion_contraction AS
SELECT
    month,
    segment,
    channel,
    region,
    plan,
    SUM(CASE WHEN event_type = 'upgrade' THEN mrr_delta ELSE 0 END) AS expansion_mrr,
    SUM(CASE WHEN event_type = 'downgrade' THEN -mrr_delta ELSE 0 END) AS contraction_mrr
FROM v_driver_event_contrib
GROUP BY 1,2,3,4,5;

-- 4) New MRR drivers (new + reactivation)
CREATE OR REPLACE VIEW v_driver_new_mrr AS
SELECT
    month,
    segment,
    channel,
    region,
    plan,
    SUM(CASE WHEN event_type IN ('new','reactivation') THEN mrr_delta ELSE 0 END) AS new_mrr
FROM v_driver_event_contrib
GROUP BY 1,2,3,4,5;
"""