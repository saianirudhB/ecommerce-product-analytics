-- ===========================================================================
-- 01_data_quality.sql   --   "Can I trust this data?"
-- ---------------------------------------------------------------------------
-- Run this FIRST, before any analysis. If the inputs are wrong, every metric
-- downstream is wrong. This file uses only basic SQL: SELECT, COUNT, WHERE,
-- GROUP BY, ORDER BY.
--
-- Run it:   make psql   then   \i sql/01_data_quality.sql
-- ===========================================================================


-- 1. How big is the table? -------------------------------------------------
-- COUNT(*) counts rows. This is our anchor number for every later percentage.
SELECT count(*) AS total_events FROM events;


-- 2. What date range does the data cover? --------------------------------
-- Sanity check: October 2019 should run 2019-10-01 to 2019-10-31.
SELECT
    min(event_time) AS first_event,
    max(event_time) AS last_event
FROM events;


-- 3. What event types exist, and how common is each? --------------------
-- GROUP BY collapses rows that share a value; COUNT(*) counts each group.
-- The ratio column turns raw counts into a share of the whole.
SELECT
    event_type,
    count(*)                                             AS events,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2)   AS pct_of_events
FROM events
GROUP BY event_type
ORDER BY events DESC;


-- 4. Missing values -----------------------------------------------------
-- Every column that is allowed to be NULL - how much is actually missing?
-- COUNT(col) ignores NULLs, so (total - COUNT(col)) = number of NULLs.
SELECT
    count(*)                                   AS rows,
    count(*) - count(category_code)            AS null_category_code,
    count(*) - count(brand)                    AS null_brand,
    count(*) - count(price)                    AS null_price,
    count(*) - count(user_session)             AS null_user_session,
    round(100.0 * (count(*) - count(brand))         / count(*), 1) AS pct_null_brand,
    round(100.0 * (count(*) - count(category_code)) / count(*), 1) AS pct_null_category_code
FROM events;


-- 5. Impossible / suspicious values -----------------------------------
-- Price should never be negative. Zero price is worth knowing about.
SELECT
    count(*) FILTER (WHERE price < 0)   AS negative_price,
    count(*) FILTER (WHERE price = 0)   AS zero_price,
    count(*) FILTER (WHERE price IS NULL) AS null_price
FROM events;


-- 6. Exact duplicate rows --------------------------------------------
-- REES46 is known to contain some fully-duplicated event rows. We keep the
-- raw data as-is, but we must KNOW the size of the issue so we can decide
-- per-metric whether to de-duplicate.
SELECT count(*) AS duplicate_row_groups
FROM (
    SELECT event_time, event_type, product_id, user_id, user_session, price
    FROM events
    GROUP BY event_time, event_type, product_id, user_id, user_session, price
    HAVING count(*) > 1
) d;


-- 7. Referential sanity: can a purchase exist without a prior view? ----
-- Not a hard error (a user can deep-link to a product page), but the share
-- tells us how "clean" the funnel is.
WITH purchases AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'purchase'
),
views AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'view'
)
SELECT
    count(*)                                              AS purchased_pairs,
    count(*) FILTER (WHERE v.user_id IS NULL)             AS purchased_never_viewed,
    round(100.0 * count(*) FILTER (WHERE v.user_id IS NULL) / count(*), 2) AS pct
FROM purchases p
LEFT JOIN views v USING (user_id, product_id);


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "I always start with a data-quality pass: row counts, date coverage,
--  null rates, impossible values, and duplicates. On the REES46 data the
--  key finding was a small share of exact duplicate events and very high
--  null rates on brand and category_code, which I handled explicitly in
--  each metric rather than silently."
-- ---------------------------------------------------------------------------
