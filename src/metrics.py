"""Build the analytics layer and export Power BI-ready CSVs.

WHAT : creates a set of tidy `analytics.*` views in PostgreSQL (one row per
       thing, clearly named columns) and dumps each to analytics/exports/*.csv.
WHY  : dashboards should read from a small, stable, documented set of tables -
       not from ad-hoc queries against 42M raw rows. This is the "semantic
       layer" between raw data and the dashboard.

Run:  python src/metrics.py
Prereq: sql/05 and sql/06 have been run (customer_metrics, ab_test_sessions),
        or just run this - it (re)builds everything it needs.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from db import get_conn, get_engine

EXPORT_DIR = Path(__file__).resolve().parents[1] / "analytics" / "exports"

# ---------------------------------------------------------------------------
# 1. SQL that builds the analytics layer. Plain views = always up to date.
# ---------------------------------------------------------------------------
# customer_metrics is a 42M-row aggregation (~2 min). Built once, then reused.
CUSTOMER_METRICS_SQL = r"""
DROP TABLE IF EXISTS customer_metrics CASCADE;
CREATE TABLE customer_metrics AS
WITH base AS (
    SELECT
        user_id,
        count(*)                                        AS events,
        count(DISTINCT user_session)                    AS sessions,
        count(DISTINCT date_trunc('day', event_time))   AS active_days,
        count(*) FILTER (WHERE event_type='view')       AS views,
        count(*) FILTER (WHERE event_type='cart')       AS carts,
        count(*) FILTER (WHERE event_type='purchase')   AS purchases,
        count(DISTINCT date_trunc('day', event_time))
            FILTER (WHERE event_type='purchase')        AS purchase_days,
        coalesce(sum(price) FILTER (WHERE event_type='purchase'),0) AS revenue
    FROM events GROUP BY user_id
)
SELECT *,
    round(revenue / NULLIF(purchases,0), 2)  AS avg_order_value,
    (purchases > 0)                          AS is_buyer,
    (purchase_days > 1)                      AS is_repeat_buyer,
    CASE WHEN purchases = 0            THEN 'browser'
         WHEN purchase_days = 1       THEN 'one_time'
         WHEN purchase_days BETWEEN 2 AND 3 THEN 'occasional'
         ELSE 'frequent' END                 AS segment
FROM base;
"""

BUILD_SQL = r"""
CREATE SCHEMA IF NOT EXISTS analytics;

-- ---- EXECUTIVE KPIs : one tall table (metric, value) ----------------------
DROP VIEW IF EXISTS analytics.kpi_summary CASCADE;
CREATE VIEW analytics.kpi_summary AS
WITH f AS (
  SELECT
    count(*)                          AS events,
    count(*) FILTER (WHERE event_type='view')     AS view_events,
    count(DISTINCT user_id)           AS users,
    count(DISTINCT user_session)      AS sessions,
    count(*) FILTER (WHERE event_type='purchase')             AS purchase_events,
    count(DISTINCT user_id) FILTER (WHERE event_type='view')  AS users_viewed,
    count(DISTINCT user_id) FILTER (WHERE event_type='cart')  AS users_carted,
    count(DISTINCT user_id) FILTER (WHERE event_type='purchase') AS users_purchased,
    round(sum(price) FILTER (WHERE event_type='purchase'),2)  AS purchase_revenue
  FROM events
)
SELECT 'events'                AS metric, events::numeric            AS value FROM f UNION ALL
SELECT 'users',                users::numeric                       FROM f UNION ALL
SELECT 'sessions',             sessions::numeric                    FROM f UNION ALL
SELECT 'purchase_events',      purchase_events::numeric             FROM f UNION ALL
SELECT 'purchase_revenue',     purchase_revenue                     FROM f UNION ALL
SELECT 'pct_events_view',      round(100.0*view_events/events,2)     FROM f UNION ALL
SELECT 'users_viewed',         users_viewed::numeric                FROM f UNION ALL
SELECT 'users_carted',         users_carted::numeric                FROM f UNION ALL
SELECT 'users_purchased',      users_purchased::numeric             FROM f UNION ALL
SELECT 'view_to_cart_pct',     round(100.0*users_carted/users_viewed,2)     FROM f UNION ALL
SELECT 'view_to_purchase_pct', round(100.0*users_purchased/users_viewed,2)  FROM f;

-- ---- FUNNEL : one row per stage ------------------------------------------
DROP VIEW IF EXISTS analytics.funnel_metrics CASCADE;
CREATE VIEW analytics.funnel_metrics AS
WITH uf AS (
  SELECT user_id,
    bool_or(event_type='view')     AS viewed,
    bool_or(event_type='cart')     AS carted,
    bool_or(event_type='purchase') AS purchased
  FROM events GROUP BY user_id
),
s AS (
  SELECT 1 AS stage_no, 'Viewed'        AS stage, count(*) FILTER (WHERE viewed)    AS users FROM uf
  UNION ALL SELECT 2, 'Added to cart', count(*) FILTER (WHERE carted)    FROM uf
  UNION ALL SELECT 3, 'Purchased',     count(*) FILTER (WHERE purchased) FROM uf
)
SELECT stage_no, stage, users,
  round(100.0*users / first_value(users) OVER (ORDER BY stage_no), 2) AS pct_of_top,
  lag(users) OVER (ORDER BY stage_no) - users                        AS users_lost_from_prev,
  round(100.0*(lag(users) OVER (ORDER BY stage_no) - users)
            / lag(users) OVER (ORDER BY stage_no), 1)                AS drop_off_pct
FROM s ORDER BY stage_no;

-- ---- PRODUCT / CATEGORY -------------------------------------------------
DROP VIEW IF EXISTS analytics.product_metrics CASCADE;
CREATE VIEW analytics.product_metrics AS
WITH cat AS (
  SELECT
    coalesce(category_code, '(uncategorised)') AS category_code,
    split_part(coalesce(category_code,'(uncategorised)'), '.', 1) AS category_l1,
    count(DISTINCT user_id) FILTER (WHERE event_type='view')     AS viewers,
    count(DISTINCT user_id) FILTER (WHERE event_type='cart')     AS carters,
    count(DISTINCT user_id) FILTER (WHERE event_type='purchase') AS buyers,
    count(*) FILTER (WHERE event_type='purchase')                AS units,
    round(sum(price) FILTER (WHERE event_type='purchase'),2)     AS revenue,
    round(avg(price) FILTER (WHERE event_type='purchase'),2)     AS avg_price
  FROM events GROUP BY 1,2
)
SELECT *,
  round(100.0*carters/NULLIF(viewers,0),2) AS view_to_cart_pct,
  round(100.0*buyers /NULLIF(viewers,0),2) AS view_to_purchase_pct,
  round(100.0*revenue/sum(revenue) OVER (),2) AS pct_of_revenue
FROM cat
WHERE viewers >= 500 AND buyers > 0     -- keep rows where every rate is real
ORDER BY revenue DESC;

DROP VIEW IF EXISTS analytics.brand_metrics CASCADE;
CREATE VIEW analytics.brand_metrics AS
WITH br AS (
  SELECT brand,
    count(DISTINCT user_id) FILTER (WHERE event_type='view')     AS viewers,
    count(DISTINCT user_id) FILTER (WHERE event_type='purchase') AS buyers,
    count(*) FILTER (WHERE event_type='purchase')                AS units,
    round(sum(price) FILTER (WHERE event_type='purchase'),2)     AS revenue
  FROM events WHERE brand IS NOT NULL GROUP BY brand
)
SELECT *,
  round(100.0*buyers/NULLIF(viewers,0),2) AS view_to_purchase_pct
FROM br WHERE viewers >= 500
ORDER BY revenue DESC;

-- ---- PRICE BAND vs conversion ----------------------------------------
DROP VIEW IF EXISTS analytics.price_conversion CASCADE;
CREATE VIEW analytics.price_conversion AS
WITH pp AS (
  SELECT product_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY price) AS med_price
  FROM events WHERE event_type='view' AND price > 0 GROUP BY product_id
),
pc AS (
  SELECT product_id,
    count(DISTINCT user_id) FILTER (WHERE event_type='view')     AS viewers,
    count(DISTINCT user_id) FILTER (WHERE event_type='purchase') AS buyers
  FROM events GROUP BY product_id
)
SELECT
  -- NOTE: the source data does not state a currency; treat as generic monetary units.
  CASE WHEN med_price<10 THEN '1. <10'      WHEN med_price<25 THEN '2. 10-25'
       WHEN med_price<50 THEN '3. 25-50'    WHEN med_price<100 THEN '4. 50-100'
       WHEN med_price<250 THEN '5. 100-250' WHEN med_price<500 THEN '6. 250-500'
       ELSE '7. 500+' END                     AS price_band,
  count(*)                                     AS products,
  sum(viewers)                                 AS viewers,
  sum(buyers)                                  AS buyers,
  round(100.0*sum(buyers)/NULLIF(sum(viewers),0),2) AS view_to_purchase_pct
FROM pp JOIN pc USING (product_id)
GROUP BY price_band ORDER BY price_band;

-- ---- CUSTOMER SEGMENTS (compact, dashboard-friendly) ------------------
DROP VIEW IF EXISTS analytics.customer_segments CASCADE;
CREATE VIEW analytics.customer_segments AS
SELECT
  segment,
  count(*)                                              AS users,
  round(100.0*count(*)/sum(count(*)) OVER (),1)         AS pct_users,
  round(sum(revenue)::numeric,2)                        AS revenue,
  round(100.0*sum(revenue)/sum(sum(revenue)) OVER (),1) AS pct_revenue,
  round(avg(sessions),1)                                AS avg_sessions,
  round(avg(active_days),1)                             AS avg_active_days,
  round(avg(avg_order_value),2)                         AS avg_order_value
FROM customer_metrics GROUP BY segment
ORDER BY revenue DESC;

-- ---- DAILY TREND ----------------------------------------------------
DROP VIEW IF EXISTS analytics.daily_trend CASCADE;
CREATE VIEW analytics.daily_trend AS
WITH ud AS (
  SELECT date_trunc('day',event_time)::date AS day, user_id,
    bool_or(event_type='view') viewed, bool_or(event_type='purchase') purchased
  FROM events GROUP BY 1,2
)
SELECT day,
  count(*) FILTER (WHERE viewed)    AS users_viewed,
  count(*) FILTER (WHERE purchased) AS users_purchased,
  round(100.0*count(*) FILTER (WHERE purchased)/count(*) FILTER (WHERE viewed),2) AS view_to_purchase_pct
FROM ud GROUP BY day ORDER BY day;
"""

EXPORTS = {
    "kpi_summary":        "SELECT * FROM analytics.kpi_summary",
    "funnel_metrics":     "SELECT * FROM analytics.funnel_metrics",
    "product_metrics":    "SELECT * FROM analytics.product_metrics",
    "brand_metrics":      "SELECT * FROM analytics.brand_metrics",
    "price_conversion":   "SELECT * FROM analytics.price_conversion",
    "customer_segments":  "SELECT * FROM analytics.customer_segments",
    "daily_trend":        "SELECT * FROM analytics.daily_trend",
}


def build(rebuild_customers: bool = False) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.customer_metrics')")
        exists = cur.fetchone()[0] is not None
        if rebuild_customers or not exists:
            print("Building customer_metrics (42M-row aggregation, ~2 min) ...")
            cur.execute(CUSTOMER_METRICS_SQL)
            conn.commit()
        else:
            print("Reusing existing customer_metrics (pass --rebuild to refresh).")

        print("Building analytics.* views ...")
        cur.execute(BUILD_SQL)
        conn.commit()
    print("  done.")


def export() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    for name, sql in EXPORTS.items():
        df = pd.read_sql(sql, engine)
        path = EXPORT_DIR / f"{name}.csv"
        df.to_csv(path, index=False)
        print(f"  wrote {path.relative_to(Path.cwd())}  ({len(df)} rows)")


def main() -> None:
    import sys
    build(rebuild_customers="--rebuild" in sys.argv)
    export()
    print("\nNext: `python src/ab_test.py` for ab_test_results.csv, then open the "
          "notebook or point Power BI at the analytics.* views / the exports folder.")


if __name__ == "__main__":
    main()
