from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import duckdb


@dataclass(frozen=True)
class ReportInputConfig:
    db_path: Path = Path("db/revenue.duckdb")


def fetch_report_inputs(cfg: ReportInputConfig, month: str) -> dict:
    con = duckdb.connect(str(cfg.db_path))

    bridge = con.execute(
        """

        SELECT *
        FROM v_mrr_bridge_month
        WHERE month = $month::DATE;
        """,
        {"month":month},
    ).fetchdf()

    churn_by_segment = con.execute(
        """

        SELECT segment, SUM(churn_mrr) AS churn_mrr
        FROM v_driver_churn_contrib
        WHERE month = $month::DATE
        GROUP BY 1
        ORDER BY churn_mrr DESC;
        """,
        {"month":month},
    ).fetch_df()

    nrr = con.execute(
        """

        SELECT month, nrr
        FROM v_nrr_month
        WHERE month = $month::DATE;
        """,
        {"month":month},
    ).fetchdf()

    con.close()

    return {
        "bridge": bridge.to_dict(orient = "records"),
        "churn_by_segment": churn_by_segment.to_dict(orient="records"),
        "nrr": nrr.to_dict(orient="records"),
    }