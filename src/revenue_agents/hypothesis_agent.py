from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


import duckdb
import pandas as pd


@dataclass(frozen = True)
class HypothesisConfig:
    db_path: Path = Path("db/revenue.duckdb")
    churn_share_threshold: float = 0.6 # 60%+ of churn from a slice is "dominant"


def run_hypothesis_agent(cfg: HypothesisConfig, month: str) -> None:
    if not cfg.db_path.exists():
        raise FileNotFoundError("DuckDB not found. Run previous steps first.")
    
    con = duckdb.connect(str(cfg.db_path))

    # Pull churn by segment for the month
    churn_df = con.execute(
        """

        SELECT segment, SUM(churn_mrr) AS churn_mrr
        FROM v_driver_churn_contrib
        WHERE month = $month::DATE
        GROUP BY 1
        ORDER BY churn_mrr DESC;
        """,
        {"month": month},
    ).fetchdf()

    total_churn = churn_df["churn_mrr"].sum()
    churn_df["churn_share"] = churn_df["churn_mrr"] / total_churn

    print("\n=== HYPOTHESIS AGENT OUTPUT ===")
    print(f"Month analyzed: {month}")
    print("\n-- Churn distribution --")
    print(churn_df)

    hypotheses = []

    for _, row in churn_df.iterrows():
        if row["churn_share"] >= cfg.churn_share_threshold:
            seg = row["segment"]

            hypotheses.append(
                {
                    "hypothesis": f"{seg} churn is the primary driver of revenue loss this month.",
                    "evidence": f"{row['churn_share']: 0%} of churn MRR comes from {seg} customers.",
                    "next_checks": [
                        f"Break down {seg} churn by plan",
                        f"Break down {seg} churn by channel",
                        f"Compare {seg} churn rate vs prior 3-month average",
                        f"Check upgrade->cancel sequence for {seg} customers",
                    ],
                    "confirm_metric": f"{seg} segment churn rate, churn MRR by plan",
                }
            )
    if not hypotheses:
        hypotheses.append(
            {
                "hyppothesis": "No single segment dominates churn; churn is broadly distributed.",
                "evidence": "No segment exceeds dominance threshold.",
                "next_checks": [
                    "Analyse churn by plan",
                    "Analyze churn by acquisition channel",
                    "Look for pricing or seasonal effects",
                ],
                "confirm_metric": "Churn MRR distribution across segments/plan",
            }
        )
    
    #Output hypotheses cleanly
    for i, h in enumerate(hypotheses,1):
        print(f"\nHypothesis {i}")
        print("Statement :", h["hypothesis"])
        print("Evidence :", h["evidence"])
        print("Next steps:")
        for step in h["next_checks"]:
            print(" -", step)
        print("Metric to watch:", h["confirm_metric"])

    con.close()
    print("\n Hypothesis generation complete.")

if __name__ == "__main__":
    run_hypothesis_agent(HypothesisConfig(), month = "2024-12-01")
