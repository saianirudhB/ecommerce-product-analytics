-- ===========================================================================
-- 04_product_metrics.sql   --   "Which categories, brands and price points
--                                convert best?"
-- ---------------------------------------------------------------------------
-- New SQL here: multiple JOINs of CTEs, NULLIF to avoid divide-by-zero,
-- width_bucket() for price banding, HAVING to filter aggregates,
-- window functions for ranking (RANK / percent share).
--
-- PERFORMANCE NOTE: several queries here scan all 42M rows and compute
-- per-product medians, so this file takes ~5-6 minutes end to end on a laptop.
-- For repeated/interactive use, query the pre-built analytics.* views instead
-- (see src/metrics.py) - they hold the same numbers.
--
-- IMPORTANT: this is OBSERVATIONAL. "Category X converts higher" does NOT mean
-- "moving traffic to X will raise conversion" - the shoppers, intent and price
-- mix differ. We describe associations, we do not claim causes.
-- ===========================================================================


-- 1. CATEGORY PERFORMANCE --------------------------------------------
-- For each category: unique viewers, carters, buyers, and the conversion
-- rates between them. We measure at USER level within the category.
WITH cat AS (
    SELECT
        category_code,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'view')     AS viewers,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'cart')     AS carters,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'purchase') AS buyers,
        count(*) FILTER (WHERE event_type = 'purchase')                AS purchases,
        round(sum(price) FILTER (WHERE event_type = 'purchase'), 2)    AS revenue,
        round(avg(price) FILTER (WHERE event_type = 'purchase'), 2)    AS avg_order_price
    FROM events
    WHERE category_code IS NOT NULL
    GROUP BY category_code
)
SELECT
    category_code,
    viewers,
    carters,
    buyers,
    purchases,
    revenue,
    avg_order_price,
    round(100.0 * carters / NULLIF(viewers, 0), 2) AS view_to_cart_pct,
    round(100.0 * buyers  / NULLIF(viewers, 0), 2) AS view_to_purchase_pct,
    -- share of total purchase revenue, as a window over the whole result
    round(100.0 * revenue / sum(revenue) OVER (), 2) AS pct_of_revenue
FROM cat
WHERE viewers >= 500          -- HAVING-style guard: ignore tiny categories with noisy rates
ORDER BY view_to_purchase_pct DESC
LIMIT 25;


-- 2. BRAND PERFORMANCE ---------------------------------------------
WITH br AS (
    SELECT
        brand,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'view')     AS viewers,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'purchase') AS buyers,
        count(*) FILTER (WHERE event_type = 'purchase')                AS purchases,
        round(sum(price) FILTER (WHERE event_type = 'purchase'), 2)    AS revenue
    FROM events
    WHERE brand IS NOT NULL
    GROUP BY brand
)
SELECT
    brand,
    viewers,
    buyers,
    purchases,
    revenue,
    round(100.0 * buyers / NULLIF(viewers, 0), 2) AS view_to_purchase_pct,
    rank() OVER (ORDER BY revenue DESC)           AS revenue_rank
FROM br
WHERE viewers >= 1000
ORDER BY revenue DESC
LIMIT 25;


-- 3. PRICE vs CONVERSION --------------------------------------------
-- Band each PRODUCT by its typical (median) viewed price, then measure
-- conversion within each band. width_bucket(value, low, high, n) returns
-- which of n equal-width buckets the value falls in.
WITH product_price AS (
    SELECT
        product_id,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY price) AS med_price
    FROM events
    WHERE event_type = 'view' AND price > 0
    GROUP BY product_id
),
product_conv AS (
    SELECT
        product_id,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'view')     AS viewers,
        count(DISTINCT user_id) FILTER (WHERE event_type = 'purchase') AS buyers
    FROM events
    GROUP BY product_id
),
joined AS (
    SELECT
        CASE
            WHEN pp.med_price < 10   THEN '1. <10'
            WHEN pp.med_price < 25   THEN '2. 10-25'
            WHEN pp.med_price < 50   THEN '3. 25-50'
            WHEN pp.med_price < 100  THEN '4. 50-100'
            WHEN pp.med_price < 250  THEN '5. 100-250'
            WHEN pp.med_price < 500  THEN '6. 250-500'
            ELSE '7. 500+'
        END                       AS price_band,
        pc.viewers,
        pc.buyers
    FROM product_price pp
    JOIN product_conv  pc USING (product_id)
)
SELECT
    price_band,
    count(*)                                          AS products,
    sum(viewers)                                       AS viewers,
    sum(buyers)                                        AS buyers,
    round(100.0 * sum(buyers) / NULLIF(sum(viewers), 0), 2) AS view_to_purchase_pct
FROM joined
GROUP BY price_band
ORDER BY price_band;


-- 4. TOP PRODUCTS BY REVENUE, with running cumulative share --------
-- Classic "how concentrated is revenue?" (Pareto / 80-20) check.
WITH prod AS (
    SELECT
        product_id,
        max(category_code)                       AS category_code,
        max(brand)                               AS brand,
        count(*) FILTER (WHERE event_type = 'purchase')             AS units,
        round(sum(price) FILTER (WHERE event_type = 'purchase'), 2) AS revenue
    FROM events
    GROUP BY product_id
)
SELECT
    product_id, category_code, brand, units, revenue,
    round(100.0 * revenue / sum(revenue) OVER (), 3)                       AS pct_of_revenue,
    round(100.0 * sum(revenue) OVER (ORDER BY revenue DESC)
                / sum(revenue) OVER (), 2)                                 AS cumulative_pct
FROM prod
WHERE revenue > 0
ORDER BY revenue DESC
LIMIT 30;


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "I profiled products, categories and brands on view->purchase conversion
--  and revenue, guarding against divide-by-zero with NULLIF and dropping
--  low-volume groups so rates weren't dominated by noise. I was careful to
--  frame this as observational: higher-converting categories tend to be
--  lower-priced, habitual purchases - that's an association, not proof that
--  changing the price would move conversion."
-- ---------------------------------------------------------------------------
