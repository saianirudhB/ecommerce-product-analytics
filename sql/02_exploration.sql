-- ===========================================================================
-- 02_exploration.sql   --   "What is in this dataset?"
-- ---------------------------------------------------------------------------
-- Descriptive analysis only. We are DESCRIBING what happened, not explaining
-- why and not predicting. New SQL here: COUNT(DISTINCT ...), date_trunc(),
-- simple aggregates (avg, min, max, percentile).
-- ===========================================================================


-- 1. The headline counts ------------------------------------------------
-- COUNT(DISTINCT x) counts unique values, not rows. This is how we go from
-- "42M events" to "how many actual people / sessions / products".
SELECT
    count(*)                        AS events,
    count(DISTINCT user_id)         AS users,
    count(DISTINCT user_session)    AS sessions,
    count(DISTINCT product_id)      AS products,
    count(DISTINCT category_id)     AS categories,
    count(DISTINCT brand)           AS brands
FROM events;


-- 2. Activity by day --------------------------------------------------
-- date_trunc('day', ts) chops a timestamp down to midnight, so rows from the
-- same calendar day group together. Good for spotting gaps or spikes.
SELECT
    date_trunc('day', event_time)::date AS day,
    count(*)                             AS events,
    count(DISTINCT user_id)              AS users,
    count(*) FILTER (WHERE event_type = 'purchase') AS purchases
FROM events
GROUP BY day
ORDER BY day;


-- 3. Activity by hour of day ----------------------------------------
-- EXTRACT(hour FROM ts) pulls the hour (0-23). Reveals the daily rhythm of
-- shopping - useful context for a Product Analyst talking about traffic.
SELECT
    EXTRACT(hour FROM event_time)::int AS hour_utc,
    count(*)                            AS events,
    count(*) FILTER (WHERE event_type = 'purchase') AS purchases
FROM events
GROUP BY hour_utc
ORDER BY hour_utc;


-- 4. Sessions per user (distribution) ------------------------------
-- Two-step aggregation with a CTE: first count sessions per user, then
-- bucket users by how many sessions they had.
WITH per_user AS (
    SELECT user_id, count(DISTINCT user_session) AS sessions
    FROM events
    GROUP BY user_id
)
SELECT
    CASE
        WHEN sessions = 1 THEN '1 session'
        WHEN sessions BETWEEN 2 AND 3 THEN '2-3 sessions'
        WHEN sessions BETWEEN 4 AND 10 THEN '4-10 sessions'
        ELSE '11+ sessions'
    END                                    AS session_bucket,
    count(*)                               AS users,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_of_users
FROM per_user
GROUP BY session_bucket
ORDER BY min(sessions);


-- 5. Events per session (distribution) ----------------------------
WITH per_session AS (
    SELECT user_session, count(*) AS events
    FROM events
    WHERE user_session IS NOT NULL
    GROUP BY user_session
)
SELECT
    round(avg(events), 1)                                        AS avg_events_per_session,
    percentile_cont(0.5) WITHIN GROUP (ORDER BY events)          AS median_events_per_session,
    percentile_cont(0.9) WITHIN GROUP (ORDER BY events)          AS p90_events_per_session,
    max(events)                                                  AS max_events_per_session
FROM per_session;


-- 6. Price distribution -------------------------------------------
-- percentile_cont gives a value at a given percentile. p50 = median.
-- Averages hide skew; percentiles show it.
SELECT
    round(min(price), 2)                                           AS min_price,
    round(percentile_cont(0.25) WITHIN GROUP (ORDER BY price)::numeric, 2) AS p25,
    round(percentile_cont(0.50) WITHIN GROUP (ORDER BY price)::numeric, 2) AS median,
    round(avg(price), 2)                                           AS mean,
    round(percentile_cont(0.75) WITHIN GROUP (ORDER BY price)::numeric, 2) AS p75,
    round(percentile_cont(0.99) WITHIN GROUP (ORDER BY price)::numeric, 2) AS p99,
    round(max(price), 2)                                           AS max_price
FROM events
WHERE price IS NOT NULL AND price > 0;


-- 7. Top categories and brands by raw volume ---------------------
SELECT category_code, count(*) AS events
FROM events
WHERE category_code IS NOT NULL
GROUP BY category_code
ORDER BY events DESC
LIMIT 15;

SELECT brand, count(*) AS events
FROM events
WHERE brand IS NOT NULL
GROUP BY brand
ORDER BY events DESC
LIMIT 15;


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "Exploration is descriptive: how many users, sessions, products; how
--  activity moves through the day; how price and session length are
--  distributed. I lean on COUNT(DISTINCT) and percentiles rather than
--  averages, because e-commerce distributions are heavily skewed."
-- ---------------------------------------------------------------------------
