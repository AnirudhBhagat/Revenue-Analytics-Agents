# 📈 Multi-Agent Revenue Analytics System

A production-style, multi-agent analytics system that transforms raw subscription events into
**trusted revenue metrics, driver analysis, and executive-ready insights**.

> Designed to mirror how modern data, finance, and growth teams analyze MRR, churn, and retention —
> with strict guardrails to prevent metric hallucination.

---

## 🚀 Key Features

- **Event-driven revenue model** (new, upgrade, downgrade, cancel, reactivation)
- **Reconciled MRR bridge** (Start → End MRR with zero drift)
- **Customer-level MRR ledger** for accurate churn & NRR
- **Change Detection Agent** to identify revenue drivers
- **Hypothesis Agent** that generates testable explanations
- **Executive Summary Agent** producing leadership-ready narratives
- **Markdown report export** for sharing and documentation
- **Zero-cost, fully local stack**

---

## 🧠 Architecture

```mermaid
flowchart LR
    A[Synthetic Data Generator] --> B[DuckDB]
    B --> C[Metrics Builder]
    C --> D[MRR Bridge & KPIs]
    D --> E[Change Detection Agent]
    E --> F[Hypothesis Agent]
    F --> G[Executive Summary Agent]
    G --> H[Markdown Report]


📊 Metrics Produced

Monthly MRR / ARR

MRR Bridge (New, Expansion, Contraction, Churn)

Logo churn rate

Gross revenue churn

Net Revenue Retention (NRR)

All metrics are derived deterministically from event data and fully auditable.

🛠 Tech Stack

Python, Pandas, NumPy

DuckDB (analytics engine)

SQL-first metric definitions

Optional LLM integration (guarded, narrative-only)

▶️ How to Run

# Generate data, load DB, validate
python scripts/run_generate_and_load.py

# Build metrics
python -m src.revenue_agents.build_metrics

# Run change detection
python -m src.revenue_agents.change_detection_agent

# Generate executive summary
python -m src.revenue_agents.exec_summary_agent

🧪 Design Decisions

Synthetic data used to control churn and expansion drivers

LLMs never compute metrics — only summarize validated outputs

Event-based modeling enables perfect reconciliation

Agents produce artifacts, not free-form answers
