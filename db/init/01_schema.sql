-- ===========================================================================
-- 01_schema.sql
-- Runs automatically the first time the Docker volume is created.
-- Creates the raw events table for the REES46 "E-commerce Behavior Data
-- from a Multi-Category Store" dataset.
-- ===========================================================================

-- --- Why a STAGING table first? -------------------------------------------
-- The CSV is machine-generated and mostly clean, but bulk loading is safest
-- when the load target accepts anything, and we cast to strict types after.
-- For this project the data is clean enough to load straight into a typed
-- table, so we keep ONE table and document the type choices below.

CREATE TABLE IF NOT EXISTS events (
    event_time      timestamptz   NOT NULL,   -- the CSV stores "... UTC"; timestamptz keeps the instant unambiguous
    event_type      text          NOT NULL,   -- only 3 values (view/cart/purchase); a CHECK is cheaper than an enum to maintain
    product_id      bigint        NOT NULL,   -- numeric id; fits int today but bigint gives headroom and matches the id family
    category_id     bigint        NOT NULL,   -- 19-digit values (e.g. 2053013552326770905) exceed int's 2.1B limit -> bigint required
    category_code   text          NULL,       -- dotted hierarchy "electronics.smartphone"; often missing -> nullable
    brand           text          NULL,       -- free text, frequently missing -> nullable
    price           numeric(10,2) NULL,       -- money: exact decimal, never float (float rounding corrupts sums/averages)
    user_id         bigint        NOT NULL,   -- large numeric id -> bigint
    user_session    uuid          NULL,       -- the column IS a UUID; uuid type is 16 bytes vs 36 for text and validates format
    CONSTRAINT events_event_type_chk
        CHECK (event_type IN ('view', 'cart', 'purchase', 'remove_from_cart'))
);

COMMENT ON TABLE  events IS 'Raw REES46 clickstream events, one row per user action.';
COMMENT ON COLUMN events.event_time IS 'UTC timestamp of the action.';
COMMENT ON COLUMN events.user_session IS 'Session id; a session ends after ~inactivity. Used as the unit for session-level funnels.';

-- Indexes are created AFTER the bulk load (see src/ingestion.py) because
-- maintaining indexes during a 42M-row COPY makes the load much slower.
