from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.revenue_agents.report_inputs import fetch_report_inputs


@dataclass(frozen=True)
class ExecSummaryConfig:
    db_path: Path = Path("db/revenue.duckdb")


def run_exec_summary(cfg: ExecSummaryConfig, month: str) -> None:
    inputs = fetch_report_inputs(cfg, month)

    bridge = inputs["bridge"][0]
    churn_rows = inputs["churn_by_segment"]
    nrr_row = inputs["nrr"][0] if inputs["nrr"] else None

    start_mrr = bridge["start_mrr"]
    end_mrr = bridge["end_mrr"]
    net_change = end_mrr - start_mrr

    print("\n=== EXECUTIVE SUMMARY ===")
    print(f"Reporting period: {month}\n")

    # 1) What happened
    print("What happened")
    print(
        f"- Monthly MRR decreased by {abs(net_change):,.0f} "
        f"from {start_mrr:,.0f} to {end_mrr:,.0f}."
    )

    # 2) Why it happened
    print("\n Why it happened")
    print(
        f"- Churn totaled {bridge['churn_mrr']:,.0f}, exceeding combined "
        f"new({bridge['new_mrr']:,.0f}) and expansion ({bridge['expansion_mrr']:,.0f}) MRR."
    )

    top_churn = churn_rows[0]
    churn_share = top_churn["churn_mrr"] / bridge["churn_mrr"]

    print(
        f"- {top_churn['segment']} customers accounted for "
        f"{churn_share:.0%} of churned MRR."
    )

    # 3) Retention contex
    print("\n Retention context")
    if nrr_row and nrr_row["nrr"] is not None:
        print(f"- Net Revenue Retention (NRR): {nrr_row['nrr']:.3f}.")
    else:
        print("- NRR not available for this period.")


    # 4) What to do next
    print("\n Recommended next analyses")
    print("- Break down SMB churn by plan and acquisition channel.")
    print("- Compare SMB churn rate vs trailing 3-month baseline.")
    print("- Analyze upgrade -> cancel sequences for SMB cohort.")

    # 5) Confidence & caveats
    print("\n Caveats")
    print(
        "- Insights are based on subscription event data and monthly aggregation.\n"
        "- Causal drivers require follow-up cohort and behavioral analysis."
    )

    print("\n Executive summary generated.")


if __name__ == "__main__":
    run_exec_summary(ExecSummaryConfig(), month = "2024-12-01")

