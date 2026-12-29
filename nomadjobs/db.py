"""SQLite 存储：岗位 upsert、抓取运行记录与查询。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .normalize import now_utc, to_iso_utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    uid          TEXT PRIMARY KEY,
    source       TEXT NOT NULL,
    source_id    TEXT NOT NULL,
    title        TEXT NOT NULL,
    company      TEXT,
    location     TEXT,
    regions      TEXT,          -- JSON 数组
    salary       TEXT,
    has_salary   INTEGER DEFAULT 0,
    salary_rank  REAL DEFAULT 0,
    category     TEXT,
    tags         TEXT,          -- JSON 数组
    url          TEXT NOT NULL,
    apply_url    TEXT,
    published_at TEXT,
    expires_at   TEXT,
    description  TEXT,
    snippet      TEXT,
    dedup_key    TEXT,
    origin       TEXT DEFAULT 'direct',
    first_seen_at TEXT,
    last_seen_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);
CREATE INDEX IF NOT EXISTS idx_jobs_published ON jobs(published_at);
CREATE INDEX IF NOT EXISTS idx_jobs_dedup ON jobs(dedup_key);

CREATE TABLE IF NOT EXISTS source_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    started_at  TEXT,
    finished_at TEXT,
    ok          INTEGER,
    fetched     INTEGER DEFAULT 0,
    inserted    INTEGER DEFAULT 0,
    updated     INTEGER DEFAULT 0,
    note        TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_source ON source_runs(source, id);
"""

_JOB_COLS = [
    "uid", "source", "source_id", "title", "company", "location", "regions", "salary",
    "has_salary", "salary_rank", "category", "tags", "url", "apply_url", "published_at",
    "expires_at", "description", "snippet", "dedup_key", "origin",
]


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def _row_to_params(job: dict) -> dict:
    params = {}
    for col in _JOB_COLS:
        v = job.get(col)
        if col in ("regions", "tags"):
            v = json.dumps(v or [], ensure_ascii=False)
        params[col] = v
    return params


def get_existing_ids(conn: sqlite3.Connection, source: str) -> set[str]:
    cur = conn.execute("SELECT uid FROM jobs WHERE source = ?", (source,))
    return {row["uid"] for row in cur.fetchall()}


def upsert_jobs(conn: sqlite3.Connection, jobs: list[dict], *, now: datetime | None = None) -> tuple[int, int]:
    """写入岗位，返回 (新增数, 更新数)。同一 uid 重复出现时更新内容但保留 first_seen_at。"""
    ts = to_iso_utc(now)
    if not jobs:
        return 0, 0
    uids = [j["uid"] for j in jobs]
    existing: set[str] = set()
    # SQLite 变量上限 999，分批查询
    for i in range(0, len(uids), 500):
        chunk = uids[i : i + 500]
        q = "SELECT uid FROM jobs WHERE uid IN (%s)" % ",".join("?" * len(chunk))
        existing.update(r["uid"] for r in conn.execute(q, chunk).fetchall())

    cols = ["first_seen_at", "last_seen_at"] + _JOB_COLS
    placeholders = ", ".join("?" for _ in cols)
    update_clause = ", ".join(f"{c}=excluded.{c}" for c in _JOB_COLS if c != "uid")
    sql = (
        f"INSERT INTO jobs ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(uid) DO UPDATE SET {update_clause}, last_seen_at=excluded.last_seen_at"
    )
    inserted = updated = 0
    rows = []
    for j in jobs:
        p = _row_to_params(j)
        p["first_seen_at"] = ts
        p["last_seen_at"] = ts
        rows.append([p[c] for c in cols])
        if j["uid"] in existing:
            updated += 1
        else:
            inserted += 1
    conn.executemany(sql, rows)
    conn.commit()
    return inserted, updated


def record_run(
    conn: sqlite3.Connection,
    source: str,
    started_at: datetime,
    finished_at: datetime,
    *,
    ok: bool,
    fetched: int = 0,
    inserted: int = 0,
    updated: int = 0,
    note: str = "",
) -> None:
    conn.execute(
        "INSERT INTO source_runs (source, started_at, finished_at, ok, fetched, inserted, updated, note) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            source,
            to_iso_utc(started_at),
            to_iso_utc(finished_at),
            1 if ok else 0,
            fetched,
            inserted,
            updated,
            (note or "")[:500],
        ),
    )
    conn.commit()


def latest_runs(conn: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    """每个来源最近一次运行记录。"""
    out: dict[str, sqlite3.Row] = {}
    cur = conn.execute(
        "SELECT r.* FROM source_runs r "
        "JOIN (SELECT source, MAX(id) AS mid FROM source_runs GROUP BY source) m "
        "ON r.id = m.mid"
    )
    for row in cur.fetchall():
        out[row["source"]] = row
    return out


def all_jobs(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    cur = conn.execute("SELECT * FROM jobs")
    return cur.fetchall()


def counts_by_source(conn: sqlite3.Connection) -> dict[str, int]:
    cur = conn.execute("SELECT source, COUNT(*) AS n FROM jobs GROUP BY source")
    return {row["source"]: row["n"] for row in cur.fetchall()}


def total_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])


def last_success_at(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT finished_at FROM source_runs WHERE ok = 1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return row["finished_at"] if row else None


def now_iso() -> str:
    return to_iso_utc(now_utc())
