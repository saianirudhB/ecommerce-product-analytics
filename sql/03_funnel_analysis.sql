-- ===========================================================================
-- 03_funnel_analysis.sql   --   "Where do shoppers drop out?"
-- ---------------------------------------------------------------------------
-- The core Product Analyst skill. New SQL here: CTEs (WITH ...), CASE WHEN,
-- boolean aggregation with bool_or(), and self-JOINs for step-to-step rates.
--
-- METRIC DEFINITIONS (fixed for the whole project - see docs/methodology.md)
--   view      : a row with event_type = 'view'
--   cart      : a row with event_type = 'cart'
--   purchase  : a row with event_type = 'purchase'
--   "a user who X" : a user_id that has at least one X event in the period
--   view -> cart conversion  = users_with_cart / users_with_view
--   cart -> purchase          = users_with_purchase / users_with_cart
--   view -> purchase (overall)= users_with_purchase / users_with_view
--
-- We report the funnel at USER level (the business cares about people) and
-- also at SESSION level (a stricter "same-visit" funnel). Both are legitimate;
-- they answer slightly different questions.
--
-- >>> DATA CAVEAT (found in section 5, keep it in mind from the start) <<<
--   In this dataset `cart` events are UNDER-RECORDED. 53.5% of purchased
--   user+product pairs have no `cart` event at all, so "cart -> purchase"
--   comes out above 100% and is NOT a trustworthy stage rate. We therefore
--   LEAD with view -> purchase, and treat cart -> purchase as a directional
--   signal only, computed among users who *did* have a recorded cart.
-- ===========================================================================


-- 1. USER-LEVEL FUNNEL --------------------------------------------------
-- Step 1: for each user, did they ever view / cart / purchase?
--   bool_or(condition) = TRUE if the condition holds for ANY of the user's rows.
WITH user_flags AS (
    SELECT
        user_id,
        bool_or(event_type = 'view')     AS viewed,
        bool_or(event_type = 'cart')     AS carted,
        bool_or(event_type = 'purchase') AS purchased
    FROM events
    GROUP BY user_id
),
-- Step 2: count users at each stage.
counts AS (
    SELECT
        count(*) FILTER (WHERE viewed)    AS users_viewed,
        count(*) FILTER (WHERE carted)    AS users_carted,
        count(*) FILTER (WHERE purchased) AS users_purchased
    FROM user_flags
)
SELECT
    users_viewed,
    users_carted,
    users_purchased,
    round(100.0 * users_carted    / users_viewed, 2) AS view_to_cart_pct,
    round(100.0 * users_purchased / NULLIF(users_carted, 0), 2) AS cart_to_purchase_pct,
    round(100.0 * users_purchased / users_viewed, 2) AS view_to_purchase_pct
FROM counts;


-- 2. WHERE IS THE BIGGEST DROP-OFF? ----------------------------------
-- Reshape the funnel into one row per step with an absolute and relative drop.
WITH user_flags AS (
    SELECT
        user_id,
        bool_or(event_type = 'view')     AS viewed,
        bool_or(event_type = 'cart')     AS carted,
        bool_or(event_type = 'purchase') AS purchased
    FROM events
    GROUP BY user_id
),
steps AS (
    SELECT 1 AS step_no, 'viewed'    AS step, count(*) FILTER (WHERE viewed)    AS users FROM user_flags
    UNION ALL
    SELECT 2, 'added to cart', count(*) FILTER (WHERE carted)    FROM user_flags
    UNION ALL
    SELECT 3, 'purchased',     count(*) FILTER (WHERE purchased) FROM user_flags
)
SELECT
    step,
    users,
    -- LAG() is a window function: it looks at the PREVIOUS row's value.
    lag(users) OVER (ORDER BY step_no)                                   AS prev_step_users,
    lag(users) OVER (ORDER BY step_no) - users                           AS users_lost,
    round(100.0 * (lag(users) OVER (ORDER BY step_no) - users)
                / lag(users) OVER (ORDER BY step_no), 1)                 AS drop_off_pct
FROM steps
ORDER BY step_no;


-- 3. SESSION-LEVEL FUNNEL (stricter: all in one visit) ------------
WITH session_flags AS (
    SELECT
        user_session,
        bool_or(event_type = 'view')     AS viewed,
        bool_or(event_type = 'cart')     AS carted,
        bool_or(event_type = 'purchase') AS purchased
    FROM events
    WHERE user_session IS NOT NULL
    GROUP BY user_session
)
SELECT
    count(*)                                                       AS sessions,
    count(*) FILTER (WHERE viewed)                                 AS sessions_with_view,
    count(*) FILTER (WHERE carted)                                 AS sessions_with_cart,
    count(*) FILTER (WHERE purchased)                              AS sessions_with_purchase,
    round(100.0 * count(*) FILTER (WHERE carted)
                / count(*) FILTER (WHERE viewed), 2)               AS view_to_cart_pct,
    round(100.0 * count(*) FILTER (WHERE purchased)
                / NULLIF(count(*) FILTER (WHERE carted), 0), 2)    AS cart_to_purchase_pct,
    round(100.0 * count(*) FILTER (WHERE purchased)
                / count(*) FILTER (WHERE viewed), 2)               AS view_to_purchase_pct
FROM session_flags;


-- 5. THE CART CAVEAT, QUANTIFIED --------------------------------
-- How many purchased user+product pairs never had a recorded cart event?
-- If this is large, "cart -> purchase" is not a real stage rate.
WITH carted AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'cart'
),
purchased AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'purchase'
)
SELECT
    count(*)                                        AS purchased_pairs,
    count(*) FILTER (WHERE c.user_id IS NULL)       AS purchased_without_any_cart,
    round(100.0 * count(*) FILTER (WHERE c.user_id IS NULL) / count(*), 1) AS pct_missing_cart
FROM purchased p
LEFT JOIN carted c USING (user_id, product_id);
-- Result on Oct 2019: ~53.5% -> we do NOT present cart->purchase as a funnel rate.


-- 6. DEFENSIBLE ALTERNATIVE: conditional cart-to-purchase --------
-- Among users who DID record a cart, what share went on to purchase
-- (that same product)? This is a valid conditional rate.
WITH carted AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'cart'
),
purchased AS (
    SELECT DISTINCT user_id, product_id FROM events WHERE event_type = 'purchase'
)
SELECT
    count(*)                                            AS carted_pairs,
    count(*) FILTER (WHERE p.user_id IS NOT NULL)       AS carted_then_purchased,
    round(100.0 * count(*) FILTER (WHERE p.user_id IS NOT NULL) / count(*), 2)
                                                        AS cart_to_purchase_pct_conditional
FROM carted c
LEFT JOIN purchased p USING (user_id, product_id);
-- Result on Oct 2019: 499,096 carted pairs, 52.0% later purchased.


-- 4. FUNNEL BY DAY (is conversion stable over the month?) --------
WITH user_day AS (
    SELECT
        date_trunc('day', event_time)::date AS day,
        user_id,
        bool_or(event_type = 'view')     AS viewed,
        bool_or(event_type = 'cart')     AS carted,
        bool_or(event_type = 'purchase') AS purchased
    FROM events
    GROUP BY day, user_id
)
SELECT
    day,
    count(*) FILTER (WHERE viewed)                                        AS users_viewed,
    count(*) FILTER (WHERE purchased)                                     AS users_purchased,
    round(100.0 * count(*) FILTER (WHERE purchased)
                / count(*) FILTER (WHERE viewed), 2)                      AS view_to_purchase_pct
FROM user_day
GROUP BY day
ORDER BY day;


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "I built a user-level conversion funnel with CTEs: one CTE flags whether
--  each user ever viewed, carted, or purchased using bool_or(); the next
--  aggregates those flags into stage counts; then a window function (LAG)
--  computes the step-to-step drop-off. On this data the largest absolute
--  drop-off is view -> cart, so that is where a Product team should focus."
-- ---------------------------------------------------------------------------
