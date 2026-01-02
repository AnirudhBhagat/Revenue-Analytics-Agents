from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb

from src.revenue_agents.change_detection_sql import CHANGE_DETECTION_DDL

Slice = Literal["segment", "plan", "channel", "region"]


@dataclass(frozen=True)
class ChangeDetectionConfig:
    db_path: Path = Path("db/revenue.duckdb")


def _top_k(con: duckdb.DuckDBPyConnection, sql: str, params: dict, k: int = 10):
    return con.execute(sql, params).fetch_df().head(k)


def run_change_detection(cfg: ChangeDetectionConfig, month: str, k: int = 10) -> None:
    """
    
    month: 'YYYY-MM-01' format (month bucket used in the DB).
    
    """
    if not cfg.db_path.exists():
        raise FileNotFoundError(f"Missing DB: {cfg.db_path}. Run prior steps first.")
    
    con = duckdb.connect(str(cfg.db_path))
    con.execute(CHANGE_DETECTION_DDL)

    # 1) Pull the MRR bridge row for the selected month
    bridge = con.execute(
        """
        
        SELECT * 
        FROM v_mrr_bridge_month
        WHERE month = $month::DATE;
        """,
        {"month": month},
    ).fetchdf()


    if bridge.empty:
        raise ValueError(f"Month {month} not found. Use a present month in v_mrr_bridge_month.")
    
    print("\n=== CHANGE DETECTION REPORT ===")
    print(f"Month: {month}")
    print("\n-- MRR Bridge (totals) --")
    print(bridge)

    # 2) Top churn drivers by slice (segment/plan/channel/region)
    for slice_col in ["segment", "plan", "channel", "region"]:
        df = _top_k(
            con,
            f"""
            SELECT {slice_col} AS slice_value, SUM(churn_mrr) AS churn_mrr
            FROM v_driver_churn_contrib
            WHERE month = $month::DATE
            GROUP BY 1
            ORDER BY churn_mrr DESC;
            """,
            {"month": month},
            k=k,
        )
        print(f"\n-- Top churn drivers by {slice_col} --")
        print(df)

    # 3) Top contraction drivers
    for slice_col in ["segment", "plan", "channel", "region"]:
        df = _top_k(
            con,
            f"""
            SELECT {slice_col} AS slice_value, SUM(contraction_mrr) AS contraction_mrr
            FROM v_driver_expansion_contraction
            WHERE month = $month::DATE
            GROUP BY 1
            ORDER BY contraction_mrr DESC;
            """,
            {"month": month},
            k=k,
        )
        print(f"\n-- Top contraction drivers by {slice_col} --")
        print(df)

    # 4) Top expansion drivers
    for slice_col in ["segment", "plan", "channel", "region"]:
        df = _top_k(
            con,
            f"""
            SELECT {slice_col} AS slice_value, SUM(expansion_mrr) AS expansion_mrr
            FROM v_driver_expansion_contraction
            WHERE month = $month::DATE
            GROUP BY 1
            ORDER BY expansion_mrr DESC;
            """,
            {"month":month},
            k=k,
        )
        print(f"\n-- Top expansion drivers by {slice_col} --")
        print(df)

    # 5) Top new MRR drivers
    for slice_col in ["segment", "plan", "channel", "region"]:
        df = _top_k(
            con,
            f"""
            SELECT {slice_col} AS slice_value, SUM(new_mrr) AS new_mrr
            FROM v_driver_new_mrr
            WHERE month = $month::DATE
            GROUP BY 1
            ORDER BY new_mrr DESC;
            """,
            {"month": month},
            k=k,
        )
        print(f"\n-- Top new MRR drivers by {slice_col} --")
        print(df)

    con.close()
    print("\n Change detection complete.")


if __name__ == "__main__":
    # Default example month: last month in your priview output
    run_change_detection(ChangeDetectionConfig(), month = "2024-12-01", k=10)

