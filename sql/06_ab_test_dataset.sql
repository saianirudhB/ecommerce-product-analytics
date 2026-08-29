-- ===========================================================================
-- 06_ab_test_dataset.sql   --   Build the base population for a SIMULATED A/B test
-- ---------------------------------------------------------------------------
-- >>> THIS IS NOT A REAL EXPERIMENT. <<<
-- The REES46 data was not randomised. We use it only to get a REALISTIC
-- baseline conversion rate and a realistic population size. The random
-- assignment to control/treatment and the treatment effect are SIMULATED
-- in Python (src/ab_test.py / notebooks/01_ab_test_analysis.ipynb) with a
-- fixed seed. See docs/methodology.md.
--
-- EXPERIMENT DESIGN (simulated)
--   Scenario   : "A new checkout experience is proposed. Does it lift conversion?"
--   Unit       : a session (a checkout change is experienced per visit)
--   Population : sessions with at least one product view in October 2019
--   Outcome    : the session contains at least one `purchase` event (1/0)
--   This mirrors how you would actually run it: randomise visitors, measure
--   session conversion.
-- ===========================================================================


-- Build a clean one-row-per-session table with the outcome + a few covariates
-- that a real analysis might use for sanity checks or CUPED-style adjustment.
DROP TABLE IF EXISTS ab_test_sessions;
CREATE TABLE ab_test_sessions AS
SELECT
    user_session                                              AS session_id,
    min(user_id)                                              AS user_id,
    date_trunc('day', min(event_time))::date                  AS session_date,
    EXTRACT(isodow FROM min(event_time))::int                 AS weekday,      -- 1=Mon .. 7=Sun
    EXTRACT(hour   FROM min(event_time))::int                 AS start_hour,
    count(*)                                                  AS events,
    count(*) FILTER (WHERE event_type = 'view')               AS views,
    count(DISTINCT product_id)                                AS distinct_products,
    round(max(price) FILTER (WHERE event_type = 'view'), 2)   AS max_viewed_price,
    -- the outcome:
    (bool_or(event_type = 'purchase'))::int                   AS converted
FROM events
WHERE user_session IS NOT NULL
GROUP BY user_session
HAVING bool_or(event_type = 'view');          -- population = sessions with a view

CREATE INDEX idx_ab_sessions_conv ON ab_test_sessions (converted);


-- Baseline we will feed into the simulation ------------------------
SELECT
    count(*)                                          AS sessions,
    sum(converted)                                    AS conversions,
    round(100.0 * sum(converted) / count(*), 3)       AS baseline_conversion_pct
FROM ab_test_sessions;


-- Covariate sanity: conversion by weekday and by session depth ----
SELECT weekday,
       count(*)                                      AS sessions,
       round(100.0 * avg(converted), 2)              AS conversion_pct
FROM ab_test_sessions
GROUP BY weekday ORDER BY weekday;

SELECT
    CASE WHEN views = 1 THEN '1 view'
         WHEN views BETWEEN 2 AND 5 THEN '2-5 views'
         WHEN views BETWEEN 6 AND 15 THEN '6-15 views'
         ELSE '16+ views' END                        AS depth,
    count(*)                                          AS sessions,
    round(100.0 * avg(converted), 2)                 AS conversion_pct
FROM ab_test_sessions
GROUP BY depth ORDER BY min(views);


-- ---------------------------------------------------------------------------
-- INTERVIEW NOTE
-- "Because the source data isn't a randomised experiment, I didn't pretend it
--  was. I used it to derive a realistic baseline session-conversion rate and
--  sample size, then simulated the randomisation and a plausible treatment
--  effect in Python with a fixed seed, and analysed it exactly as I would a
--  real test - two-proportion z-test, confidence interval, and a check on
--  practical significance."
-- ---------------------------------------------------------------------------
