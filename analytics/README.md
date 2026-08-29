# Analytics layer

This folder is the **semantic layer**: a small, stable, documented set of
tables that dashboards and notebooks read from — never raw `events` directly.

## How it's built

`python src/metrics.py` creates views in the PostgreSQL schema **`analytics`**
and writes a CSV copy of each to [`exports/`](exports/).

| View / CSV | Grain | Used on dashboard page |
|---|---|---|
| `analytics.kpi_summary` | one row per metric (tall) | 1 — Executive Overview |
| `analytics.funnel_metrics` | one row per funnel stage | 1 — Executive Overview |
| `analytics.daily_trend` | one row per day | 1 — Executive Overview |
| `analytics.product_metrics` | one row per category | 2 — Product Analytics |
| `analytics.brand_metrics` | one row per brand | 2 — Product Analytics |
| `analytics.price_conversion` | one row per price band | 2 — Product Analytics |
| `analytics.customer_segments` | one row per segment | 2 — Product Analytics |
| `ab_test_results.csv` | one row per scenario | 3 — A/B Experiment |

`ab_test_results.csv` is produced separately by `python src/ab_test.py`.

`python src/charts.py` renders the PNG charts in [`figures/`](figures/) from the
same views — those are the images embedded in the top-level README.

## Connecting Power BI

**Option A — direct to PostgreSQL (recommended).** Power BI Desktop → *Get
Data → PostgreSQL database* → Server `localhost:5433`, Database
`ecommerce_analytics`. Import the `analytics` schema views. The Docker
container must be running (`docker compose up -d`).

**Option B — CSV extracts.** *Get Data → Folder* → point at
`analytics/exports/`. Fully portable, no database needed. These CSVs are the
only data files committed to Git (they're tiny).

See [`../dashboard/README.md`](../dashboard/README.md) for the page-by-page spec.
