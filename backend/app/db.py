"""SQLite persistence layer for community reports."""

import os
import sqlite3
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import ReportCreate, ReportResponse

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DATABASE_PATH = BACKEND_DIR / "data" / "khati.db"

_CREATE_REPORTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    batch_no TEXT,
    issue_type TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0
);
"""

_CREATE_CREATED_AT_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_reports_created_at
ON reports (created_at DESC, id DESC);
"""

_CREATE_BATCH_NO_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_reports_batch_no
ON reports (LOWER(batch_no));
"""

_SELECT_COLUMNS = (
    "id, product_name, batch_no, issue_type, lat, lng, note, created_at, is_demo"
)

_SELECT_ALL_REPORTS_SQL = (
    f"SELECT {_SELECT_COLUMNS} FROM reports ORDER BY created_at DESC, id DESC"
)

_SELECT_REPORTS_BY_BATCH_SQL = (
    f"SELECT {_SELECT_COLUMNS} FROM reports "
    "WHERE LOWER(batch_no) = LOWER(?) "
    "ORDER BY created_at DESC, id DESC"
)

_SELECT_REPORT_BY_ID_SQL = (
    f"SELECT {_SELECT_COLUMNS} FROM reports WHERE id = ?"
)

_INSERT_REPORT_SQL = """
INSERT INTO reports (
    product_name,
    batch_no,
    issue_type,
    lat,
    lng,
    note,
    created_at,
    is_demo
) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

_CHECK_DEMO_EXISTS_SQL = """
SELECT 1
FROM reports
WHERE is_demo = 1
  AND product_name = ?
  AND ((batch_no IS NULL AND ? IS NULL) OR LOWER(batch_no) = LOWER(?))
  AND issue_type = ?
  AND lat = ?
  AND lng = ?
LIMIT 1
"""


def get_database_path() -> Path:
    """Resolve the SQLite database path from DATABASE_PATH or default to backend/data/khati.db."""
    raw = os.getenv("DATABASE_PATH", "").strip()
    if not raw:
        return DEFAULT_DATABASE_PATH

    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate

    # Keep repo-relative "backend/..." working whether launched from repo root or backend/.
    if candidate.parts and candidate.parts[0] == "backend":
        return (REPO_ROOT / candidate).resolve()

    return candidate.resolve()


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """Create the reports table and indexes if they do not exist."""
    conn.execute(_CREATE_REPORTS_TABLE_SQL)
    conn.execute(_CREATE_CREATED_AT_INDEX_SQL)
    conn.execute(_CREATE_BATCH_NO_INDEX_SQL)


def _open_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection, ensuring the parent directory and schema exist."""
    target_path = db_path or get_database_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    _ensure_schema(conn)
    return conn


def init_db(db_path: Path | None = None) -> Path:
    """Initialize the SQLite database file, directory, and schema."""
    target_path = db_path or get_database_path()
    with _open_connection(target_path) as conn:
        conn.commit()
    return target_path


def _utc_now_iso() -> str:
    """Return a UTC ISO-8601 timestamp with microsecond precision for stable sorting."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _row_to_report(row: sqlite3.Row) -> ReportResponse:
    """Convert a SQLite row to a ReportResponse model."""
    return ReportResponse(
        id=int(row["id"]),
        product_name=str(row["product_name"]),
        batch_no=row["batch_no"],
        issue_type=row["issue_type"],
        lat=float(row["lat"]),
        lng=float(row["lng"]),
        note=row["note"],
        created_at=str(row["created_at"]),
        is_demo=bool(row["is_demo"]),
    )


def insert_report(
    payload: ReportCreate,
    *,
    is_demo: bool = False,
    created_at: str | None = None,
    db_path: Path | None = None,
) -> ReportResponse:
    """Insert a validated report record and return the stored ReportResponse."""
    timestamp = created_at or _utc_now_iso()
    with _open_connection(db_path) as conn:
        cursor = conn.execute(
            _INSERT_REPORT_SQL,
            (
                payload.product_name,
                payload.batch_no,
                payload.issue_type,
                payload.lat,
                payload.lng,
                payload.note,
                timestamp,
                int(is_demo),
            ),
        )
        row_id = cursor.lastrowid
        row = conn.execute(_SELECT_REPORT_BY_ID_SQL, (row_id,)).fetchone()
        conn.commit()

    if row is None:
        raise RuntimeError("Inserted report could not be reloaded from SQLite.")
    return _row_to_report(row)


def list_reports(
    batch_no: str | None = None,
    *,
    db_path: Path | None = None,
) -> list[ReportResponse]:
    """Return reports newest first, optionally filtered by exact case-insensitive batch_no."""
    cleaned_batch = batch_no.strip() if batch_no is not None else ""
    with _open_connection(db_path) as conn:
        if cleaned_batch:
            rows = conn.execute(_SELECT_REPORTS_BY_BATCH_SQL, (cleaned_batch,)).fetchall()
        else:
            rows = conn.execute(_SELECT_ALL_REPORTS_SQL).fetchall()
    return [_row_to_report(row) for row in rows]


def seed_demo_reports(
    items: Sequence[tuple[ReportCreate, str]],
    *,
    db_path: Path | None = None,
) -> tuple[int, int]:
    """Idempotently insert demo (ReportCreate, created_at) items.

    Returns (inserted_count, total_demo_count).
    """
    inserted = 0
    with _open_connection(db_path) as conn:
        for payload, created_at in items:
            exists = conn.execute(
                _CHECK_DEMO_EXISTS_SQL,
                (
                    payload.product_name,
                    payload.batch_no,
                    payload.batch_no,
                    payload.issue_type,
                    payload.lat,
                    payload.lng,
                ),
            ).fetchone()
            if exists is not None:
                continue

            conn.execute(
                _INSERT_REPORT_SQL,
                (
                    payload.product_name,
                    payload.batch_no,
                    payload.issue_type,
                    payload.lat,
                    payload.lng,
                    payload.note,
                    created_at,
                    1,
                ),
            )
            inserted += 1

        total_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM reports WHERE is_demo = 1"
        ).fetchone()
        conn.commit()

    total_demo = int(total_row["cnt"]) if total_row is not None else 0
    return inserted, total_demo
