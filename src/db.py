"""Shared database helpers.

One place that knows how to read the connection string from `.env`, so every
other script just calls `get_conn()` / `get_engine()`.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy .env.example to .env and fill it in."
        )
    return url


def get_conn():
    """A raw psycopg connection (used for fast COPY bulk loading)."""
    import psycopg

    return psycopg.connect(database_url())


def get_engine():
    """A SQLAlchemy engine (used by pandas.read_sql)."""
    from sqlalchemy import create_engine

    # pandas/SQLAlchemy want the 'postgresql+psycopg' dialect prefix
    url = database_url().replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url)


def raw_data_dir() -> Path:
    d = os.getenv("RAW_DATA_DIR")
    if not d:
        raise RuntimeError("RAW_DATA_DIR is not set in .env (see .env.example).")
    return Path(d)
