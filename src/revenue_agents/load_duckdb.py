from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

@dataclass(frozen = True)
class LoadConfig:
    data_dir: Path = Path("data")
    db_path: Path = Path("db/revenue.duckdb")
    customers_csv: str = "customers.csv"
    events_csv: str = "subscription_events.csv"


DDL = """
-- Dimension of table: customers
CREATE OR REPLACE TABLE dim_customer AS
SELECT
    customer_id:: VARCHAR AS customer_id,
    signup_date:: TIMESTAMP AS signup_date,
    segment:: VARCHAR AS segment,
    channel:: VARCHAR AS channel,
    region:: VARCHAR AS region
FROM read_csv_auto($customers_path, header = true);


-- Raw events table
CREATE OR REPLACE TABLE fact_subscription_event_raw AS
SELECT
    customer_id:: VARCHAR AS customer_id,
    event_date:: TIMESTAMP AS event_date,
    event_type:: VARCHAR AS event_type,
    plan:: VARCHAR AS plan,
    mrr_delta:: DOUBLE AS mrr_delta,
    segment:: VARCHAR AS segment,
    channel:: VARCHAR AS channel,
    region:: VARCHAR AS region
FROM read_csv_auto($events_path, header = true);


-- Canonical, cleaned events table (minimal normalization)
CREATE OR REPLACE TABLE fact_subscription_event AS
SELECT
    customer_id,
    event_date,
    LOWER(TRIM(event_type)) AS event_type,
    TRIM(plan) AS plan,
    mrr_delta,
    segment,
    channel,
    region,
    DATE_TRUNC('month', event_date):: DATE AS event_month
FROM fact_subscription_event_raw;


-- Helpful view: MRR bridge components by month
-- (This is NOT the final MRR bridge yet; it's a decomposed monthly rollup used later)
CREATE OR REPLACE VIEW v_mrr_components_monthly AS
SELECT
    event_month,
    SUM(CASE WHEN event_type IN ('new', 'reactivation') THEN mrr_delta ELSE 0 END) AS new_mrr,
    SUM(CASE WHEN event_type = 'upgrade' THEN mrr_delta ELSE 0 END) AS expansion_mrr,
    SUM(CASE WHEN event_type = 'downgrade' THEN mrr_delta ELSE 0 END) AS contraction_mrr,
    SUM(CASE WHEN event_type = 'cancel' THEN mrr_delta ELSE 0 END) AS churn_mrr,
    SUM(mrr_delta) AS net_mrr_change
FROM fact_subscription_event
GROUP BY 1
ORDER BY 1;
"""


def load_to_duckdb(cfg: LoadConfig) -> None:
    cfg.db_path.parent.mkdir(parents = True, exist_ok = True)

    customers_path = (cfg.data_dir / cfg.customers_csv).resolve()
    events_path = (cfg.data_dir / cfg.events_csv).resolve()

    if not customers_path.exists():
        raise FileNotFoundError(f"Missing: {customers_path}")
    if not events_path.exists():
        raise FileNotFoundError(f"Missing: {events_path}")
    
    con = duckdb.connect(str(cfg.db_path))

    # DuckDB prepared parameters are only supported for the last statement.
    # Replace the $customers_path and $events_path placeholders with
    # safe, quoted path literals before executing the full DDL script.
    con.execute("SET enable_progress_bar = true;")

    # Prepare safe quoted literals for substitution. Use repr to get a
    # properly quoted Python string literal (single quotes for paths).
    cust_literal = repr(str(customers_path))
    evt_literal = repr(str(events_path))

    ddl_filled = DDL.replace("$customers_path", cust_literal).replace("$events_path", evt_literal)

    # Execute the filled script as a single multi-statement string.
    con.execute(ddl_filled)

    # Basic row count sanity output
    dim_cnt = con.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    evt_cnt = con.execute("SELECT COUNT(*) FROM fact_subscription_event").fetchone()[0]

    print(f"Loaded DuckDB at: {cfg.db_path}")
    print(f"dim_customer rows: {dim_cnt}")
    print(f"fact_subscription_event rows: {evt_cnt}")

    con.close()


if __name__ == "__main__":
    load_to_duckdb(LoadConfig())


