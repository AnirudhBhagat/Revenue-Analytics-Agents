from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

@dataclass(frozen = True)
class ValidateConfig:
    db_path: Path = Path("db/revenue.duckdb")

VALID_EVENT_TYPES = ("new", "upgrade", "downgrade", "cancel", "reactivation")


def validate(cfg:ValidateConfig) -> None:
    if not cfg.db_path.exists():
        raise FileNotFoundError(f"Missing DB: {cfg.db_path}. Run load_duckdb.py first.")
    con = duckdb.connect(str(cfg.db_path))

    checks = []

    # 1) Null checks
    nulls = con.execute(
        """
        
        SELECT
            SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_customer_id,
            SUM(CASE WHEN event_date IS NULL THEN 1 ELSE 0 END) AS null_event_date,
            SUM(CASE WHEN event_type IS NULL THEN 1 ELSE 0 END) AS null_event_type,
            SUM(CASE WHEN plan IS NULL THEN 1 ELSE 0 END) AS null_plan
        FROM fact_subscription_event;
        """
    ).fetchone()
    checks.append(("Null critical fields", nulls))

    
    # 2) Event tyoe domain check
    invalid_event_types = con.execute(
        f"""
        SELECT event_type, COUNT(*) AS cnt
        FROM fact_subscription_event
        WHERE event_type NOT IN {VALID_EVENT_TYPES}
        GROUP BY 1
        ORDER BY cnt DESC;
        """
    ).fetchall()
    checks.append(("Invalid event types", invalid_event_types))

    
    # 3) Duplicate "new" events per customer sanity check
    dup_news = con.execute(
        """
        SELECT customer_id, COUNT(*) AS new_cnt
        FROM fact_subscription_event
        WHERE event_type = 'new'
        GROUP BY 1
        HAVING COUNT(*) > 1
        ORDER BY new_cnt DESC
        LIMIT 20;
        """
    ).fetchall()
    checks.append(("Customer with >1 'new' event(top 20)", dup_news))

    
    # 4) Join integrity: do all events have a matching customer?
    missing_customers = con.execute(
        """
        SELECT COUNT(*) AS missing_dim_customers
        FROM fact_subscription_event e
        LEFT JOIN dim_customer c USING (customer_id)
        WHERE c.customer_id IS NULL;
        """
    ).fetchone()[0]
    checks.append(("Events missing dim_customer", missing_customers))

    
    # 5) Sign sanity: cancels should be negative, upgrades generally positive, downgrades negative
    sign_issues = con.execute(
        """
        SELECT event_type, COUNT(*) AS cnt
        FROM fact_subscription_event
        WHERE
            (event_type = 'cancel' AND mrr_delta >= 0)
            OR (event_type = 'upgrade' AND mrr_delta <= 0)
            OR (event_type = 'downgrade' AND mrr_delta >= 0)
            OR (event_type IN ('new', 'reactivation') AND mrr_delta <= 0)
        GROUP BY 1
        ORDER BY cnt DESC;
        """
    ).fetchall()
    checks.append(("MRR delta sign issues", sign_issues))


    # 6) Quick monthly roll up sanity: net_mrr_change equals sum of components
    bridge_mismatch = con.execute(
        """
        SELECT 
            event_month,
            (new_mrr + expansion_mrr + contraction_mrr + churn_mrr) AS sum_components,
            net_mrr_change,
            (new_mrr + expansion_mrr + contraction_mrr + churn_mrr) - net_mrr_change AS diff
        FROM v_mrr_components_monthly
        WHERE ABS((new_mrr + expansion_mrr + contraction_mrr + churn_mrr) - net_mrr_change) > 1e-6
        ORDER BY event_month
        LIMIT 20;
        """
    ).fetchall()
    checks.append(("MRR bridge component mismatch (should be empty)", bridge_mismatch))


    # Print results in a readable way
    print("\n=== VALIDATION REPORT ===")
    for title, result in checks:
        print(f"\n-- {title} --")
        print (result)

    # Fail fast for serious issues
    hard_fail = False

    if any(x > 0 for x in nulls):
        hard_fail = True
        print("\n[FAIL] Nulls found in critical fields.")

    if len(invalid_event_types) > 0:
        hard_fail = True
        print("\n[FAIL] Invalid event types found.")

    if missing_customers > 0:
        hard_fail = True
        print("\n[FAIL] Some events have no matching customer in dim_customer.")

    if len(bridge_mismatch) > 0:
        hard_fail = True
        print("\n[FAIL] Monthly component sums do not reconcile to net_mrr_change.")

    if hard_fail:
        raise SystemExit("\nValidation failed. Fix issues before continuing.")
    else:
        print("\n Validation passed. You're ready for metrics computation.")
    
    con.close()

if __name__ == "__main__":
    validate(ValidateConfig())



