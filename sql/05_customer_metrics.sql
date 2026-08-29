-- ===========================================================================
-- 05_customer_metrics.sql   --   "How do customers behave over the month?"
-- ---------------------------------------------------------------------------
-- New SQL here: window functions in anger - ROW_NUMBER, LAG over PARTITION,
-- FILTER inside aggregates, and building a per-user feature table (the kind
-- of table you would hand to a data scientist or load into Power BI).
--
-- Scope note: this is ONE month of data. "Retention" and "repeat rate" here
-- mean "within October 2019", not lifetime. We say so explicitly.
-- ===========================================================================


-- 1. PER-USER SUMMARY TABLE ------------------------------------------
-- One row per user with the features a Product team actually asks about.
DROP TABLE IF EXISTS customer_metrics;
CREATE TABLE customer_metrics AS
WITH base AS (
    SELECT
        user_id,
        count(*)                                              AS events,
        count(DISTINCT user_session)                          AS sessions,
        count(DISTINCT date_trunc('day', event_time))         AS active_days,
        min(event_time)                                       AS first_seen,
        max(event_time)                                       AS last_seen,
        count(*) FILTER (WHERE event_type = 'view')           AS views,
        count(*) FILTER (WHERE event_type = 'cart')           AS carts,
        count(*) FILTER (WHERE event_type = 'purchase')       AS purchases,
        count(DISTINCT date_trunc('day', event_time))
            FILTER (WHERE event_type = 'purchase')            AS purchase_days,
        coalesce(sum(price) FILTER (WHERE event_type = 'purchase'), 0) AS revenue,
        count(DISTINCT product_id) FILTER (WHERE event_type = 'purchase') AS distinct_products_bought
    FROM events
    GROUP BY user_id
)
SELECT
    *,
    round(revenue / NULLIF(purchases, 0), 2)          AS avg_order_value,
    (purchases > 0)                                   AS is_buyer,
    (purchase_days > 1)                               AS is_repeat_buyer,
    CASE
        WHEN purchases = 0                 THEN 'browser'      -- never bought
        WHEN purchase_days = 1            THEN 'one_time'
        WHEN purchase_days BETWEEN 2 AND 3 THEN 'occasional'
        ELSE 'frequent'
    END                                              AS segment
FROM base;

-- Quick look at the segments
SELECT
    segment,
    count(*)                                              AS users,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1)    AS pct_users,
    round(sum(revenue)::numeric, 0)                       AS revenue,
    round(100.0 * sum(revenue) / sum(sum(revenue)) OVER (), 1) AS pct_revenue,
    round(avg(sessions), 1)                               AS avg_sessions,
    round(avg(avg_order_value), 2)                        AS avg_aov
FROM customer_metrics
GROUP BY segment
ORDER BY revenue DESC;


-- 2. HOW CONCENTRATED IS REVENUE? (top 1% / 5% / 10% of buyers) -----
WITH buyers AS (
    SELECT user_id, revenue,
           ntile(100) OVER (ORDER BY revenue DESC) AS pct_rank   -- 1 = top 1%
    FROM customer_metrics
    WHERE revenue > 0
)
SELECT
    CASE
        WHEN pct_rank <= 1  THEN 'top 1%'
        WHEN pct_rank <= 5  THEN 'top 2-5%'
        WHEN pct_rank <= 10 THEN 'top 6-10%'
        ELSE 'bottom 90%'
    END                                                   AS buyer_tier,
    count(*)                                               AS buyers,
    round(sum(revenue)::numeric, 0)                        AS revenue,
    round(100.0 * sum(revenue) / sum(sum(revenue)) OVER (), 1) AS pct_of_buyer_revenue
FROM buyers
GROUP BY buyer_tier
ORDER BY revenue DESC;


-- 3. TIME BETWEEN A USER'S PURCHASES -------------------------------
-- LAG() over PARTITION BY user_id ORDER BY event_time gives each purchase the
-- timestamp of that user's PREVIOUS purchase. The gap is the inter-purchase time.
WITH purchase_gaps AS (
    SELECT
        user_id,
        event_time,
        event_time - lag(event_time) OVER (PARTITION BY user_id ORDER BY event_time)
            AS gap
    FROM events
    WHERE event_type = 'purchase'
)
SELECT
    count(*) FILTER (WHERE gap IS NOT NULL)                        AS repeat_purchase_intervals,
    round(avg(EXTRACT(epoch FROM gap) / 3600)::numeric, 1)         AS avg_gap_hours,
    round((percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(epoch FROM gap) / 3600))::numeric, 1)
                                                                   AS median_gap_hours
FROM purchase_gaps
WHERE gap IS NOT NULL;


-- 4. FIRST-SESSION BEHAVIOUR vs EVENTUAL PURCHASE -----------------
-- Does what a user does in their FIRST session predict whether they ever buy?
-- ROW_NUMBER assigns 1 to each user's earliest session.
WITH session_order AS (
    SELECT
        user_id,
        user_session,
        min(event_time)                                                    AS session_start,
        row_number() OVER (PARTITION BY user_id ORDER BY min(event_time))   AS session_no,
        count(*)                                                           AS events_in_session,
        bool_or(event_type = 'cart')                                       AS carted_in_session
    FROM events
    WHERE user_session IS NOT NULL
    GROUP BY user_id, user_session
),
first_session AS (
    SELECT user_id, events_in_session, carted_in_session
    FROM session_order WHERE session_no = 1
)
SELECT
    carted_in_session                                                  AS carted_in_first_session,
    count(*)                                                           AS users,
    round(100.0 * count(*) FILTER (WHERE cm.is_buyer) / count(*), 1)    AS pct_became_buyer
FROM first_session fs
JOIN customer_metrics cm USING (user_id)
GROUP BY carted_in_session;


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "I built a per-user feature table with window functions - sessions, active
--  days, purchase frequency, revenue, AOV - and segmented users into
--  browser / one-time / occasional / frequent. Revenue was highly
--  concentrated in the top few percent of buyers. I was explicit that this
--  is single-month behaviour, so 'repeat' means 'repeat within October',
--  not lifetime retention."
-- ---------------------------------------------------------------------------
