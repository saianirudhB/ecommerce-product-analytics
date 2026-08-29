# SQL

**Dialect: PostgreSQL 16.** Run these against the Docker database
(`make psql`, then `\i sql/01_data_quality.sql`).

> If your editor underlines `FILTER (WHERE ...)`, `bool_or()`, `::date` casts or
> `percentile_cont(...) WITHIN GROUP (...)` as errors, it is linting with a
> SQL-Server/T-SQL grammar. These are all valid PostgreSQL and the files run
> cleanly — set your editor's SQL dialect to PostgreSQL to silence it.

| File | Teaches | Answers |
|---|---|---|
| `01_data_quality.sql` | `SELECT`, `COUNT`, `WHERE`, `GROUP BY` | row counts, date coverage, null rates, duplicates, impossible values |
| `02_exploration.sql` | `COUNT(DISTINCT)`, `date_trunc`, percentiles | how many users / sessions / products; activity by day and hour; price & session distributions |
| `03_funnel_analysis.sql` | CTEs, `CASE WHEN`, `bool_or()`, `LAG()` | user- and session-level view→cart→purchase funnel; biggest drop-off; the cart caveat |
| `04_product_metrics.sql` | multi-CTE `JOIN`s, `NULLIF`, `RANK()`, `width_bucket` | category / brand / price-band conversion and revenue; revenue concentration (Pareto) |
| `05_customer_metrics.sql` | `ROW_NUMBER`, `NTILE`, `PARTITION BY`, feature tables | per-user segments, revenue concentration by buyer tier, inter-purchase time, first-session behaviour |
| `06_ab_test_dataset.sql` | building a clean analysis table | one row per session with the conversion outcome + covariates for the simulated A/B test |

Files 01–03, 05, 06 run in a few seconds. **`04` scans the full 42M-row table
and computes per-product medians — it takes ~5–6 minutes.** For repeated use,
query the pre-built `analytics.*` views (`src/metrics.py`) which hold the same
numbers.
