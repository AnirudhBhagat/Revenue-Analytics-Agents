from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from src.revenue_agents.metrics_sql import METRICS_DDL


@dataclass(frozen = True)
class MetricsConfig:
    db_path: Path = Path("db/revenue.duckdb")


def build_metrics(cfg: MetricsConfig) -> None:
    if not cfg.db_path.exists():
        raise FileNotFoundError(f"Missing DB: {cfg.db_path}. Run load_duckdb.py first.")
    
    con = duckdb.connect(str(cfg.db_path))
    con.execute("SET enable_progress_bar = true;")
    con.execute(METRICS_DDL)

    # Print a small preview so you can see it worked
    print("\nCreated metrics views:")
    preview = con.execute(
        """

        SELECT
            b.month,
            b.start_mrr,
            b.end_mrr,
            b.new_mrr,
            b.expansion_mrr,
            b.contraction_mrr,
            b.churn_mrr,
            b.reconcile_diff,
            l.logo_churn_rate,
            r.gross_rev_churn_rate,
            n.nrr
        FROM v_mrr_bridge_month b
        LEFT JOIN v_logo_churn_month l USING (month)
        LEFT JOIN v_revenue_churn_month r USING (month)
        LEFT JOIN v_nrr_month n USING (month)
        ORDER BY b.month
        LIMIT 12;
        """
    ).fetchall()

    for row in preview:
        print(row)

    con.close()
    print("\n Metrics built successfully.")

if __name__ == "__main__":
    build_metrics(MetricsConfig())
