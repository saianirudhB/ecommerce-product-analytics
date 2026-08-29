"""Bulk-load REES46 monthly CSV files into PostgreSQL.

WHAT   : streams a multi-GB CSV straight into the `events` table.
WHY    : `INSERT` one row at a time would take hours for 42M rows; PostgreSQL's
         `COPY` command is the purpose-built bulk path and loads it in minutes.
HOW    : we stream the file from the host through `COPY ... FROM STDIN`, so the
         database never needs the file mounted and the path can live anywhere.

Usage:
    python src/ingestion.py --month 2019-Oct      # load October 2019
    python src/ingestion.py --month 2019-Nov      # add November 2019
    python src/ingestion.py --indexes-only        # just (re)build indexes
    python src/ingestion.py --month 2019-Oct --truncate   # reload from scratch
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from db import get_conn, raw_data_dir

CHUNK = 1 << 20  # 1 MiB read buffer

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_events_type      ON events (event_type);
CREATE INDEX IF NOT EXISTS idx_events_user      ON events (user_id);
CREATE INDEX IF NOT EXISTS idx_events_session   ON events (user_session);
CREATE INDEX IF NOT EXISTS idx_events_product   ON events (product_id);
CREATE INDEX IF NOT EXISTS idx_events_time      ON events (event_time);
CREATE INDEX IF NOT EXISTS idx_events_type_user ON events (event_type, user_id);
"""

COPY_SQL = (
    "COPY events (event_time, event_type, product_id, category_id, "
    "category_code, brand, price, user_id, user_session) "
    "FROM STDIN WITH (FORMAT csv, HEADER true)"
)


def human(n: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TiB"


def load_month(month: str, truncate: bool) -> None:
    csv_path = raw_data_dir() / f"{month}.csv"
    if not csv_path.exists():
        sys.exit(f"File not found: {csv_path}\nCheck RAW_DATA_DIR in .env.")

    total = csv_path.stat().st_size
    print(f"Loading {csv_path.name}  ({human(total)})")

    with get_conn() as conn:
        with conn.cursor() as cur:
            if truncate:
                print("  TRUNCATE events")
                cur.execute("TRUNCATE events")

            # Dropping indexes before COPY and rebuilding after is much faster.
            print("  dropping indexes (rebuilt after load)")
            cur.execute(
                "DROP INDEX IF EXISTS idx_events_type, idx_events_user, "
                "idx_events_session, idx_events_product, idx_events_time, "
                "idx_events_type_user"
            )
            conn.commit()

            start = time.time()
            read = 0
            with open(csv_path, "rb") as f, cur.copy(COPY_SQL) as copy:
                while chunk := f.read(CHUNK):
                    copy.write(chunk)
                    read += len(chunk)
                    pct = read / total * 100
                    print(f"\r  copied {pct:5.1f}%  ({human(read)})", end="", flush=True)
            conn.commit()
            print(f"\n  COPY finished in {time.time() - start:,.0f}s")

            rebuild_indexes(cur)
            conn.commit()

            cur.execute("SELECT count(*) FROM events")
            print(f"  events table now holds {cur.fetchone()[0]:,} rows")


def rebuild_indexes(cur) -> None:
    print("  building indexes + ANALYZE ...")
    start = time.time()
    cur.execute(INDEX_SQL)
    cur.execute("ANALYZE events")
    print(f"  indexes ready in {time.time() - start:,.0f}s")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--month", help="e.g. 2019-Oct (matches the CSV filename stem)")
    p.add_argument("--truncate", action="store_true", help="empty the table first")
    p.add_argument("--indexes-only", action="store_true", help="just rebuild indexes")
    args = p.parse_args()

    if args.indexes_only:
        with get_conn() as conn, conn.cursor() as cur:
            rebuild_indexes(cur)
            conn.commit()
        return

    if not args.month:
        p.error("give --month (e.g. --month 2019-Oct) or --indexes-only")
    load_month(args.month, args.truncate)


if __name__ == "__main__":
    main()
