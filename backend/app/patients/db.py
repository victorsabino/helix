"""
SQLite patient database.

Tables:
  patients, patient_variants, patient_medications,
  patient_documents, patient_alerts
"""

import sqlite3
import uuid
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "patients.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# ── Connection ─────────────────────────────────────────────────────────────────


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# Module-level connection (single-process app)
_conn: sqlite3.Connection | None = None


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = _get_conn()
    return _conn


# ── Schema ─────────────────────────────────────────────────────────────────────


def init_db() -> None:
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS patients (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            dob         TEXT,
            mrn         TEXT,
            notes       TEXT DEFAULT '',
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS patient_variants (
            id                   TEXT PRIMARY KEY,
            patient_id           TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            gene                 TEXT NOT NULL,
            variant              TEXT NOT NULL,
            phenotype            TEXT,
            source               TEXT DEFAULT 'manual',
            document_id          TEXT,
            confirmed            INTEGER DEFAULT 1,
            clinical_significance TEXT,
            notes                TEXT DEFAULT '',
            created_at           TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS patient_medications (
            id          TEXT PRIMARY KEY,
            patient_id  TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            drug_name   TEXT NOT NULL,
            dose        TEXT,
            frequency   TEXT,
            status      TEXT DEFAULT 'active',
            notes       TEXT DEFAULT '',
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS patient_documents (
            id                TEXT PRIMARY KEY,
            patient_id        TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            filename          TEXT NOT NULL,
            original_name     TEXT NOT NULL,
            content_type      TEXT,
            file_size         INTEGER DEFAULT 0,
            doc_type          TEXT DEFAULT 'genetic_test',
            extracted_text    TEXT,
            extraction_status TEXT DEFAULT 'pending',
            notes             TEXT DEFAULT '',
            uploaded_at       TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS patient_alerts (
            id              TEXT PRIMARY KEY,
            patient_id      TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            alert_type      TEXT DEFAULT 'pgx_interaction',
            severity        TEXT DEFAULT 'moderate',
            gene            TEXT,
            drug            TEXT,
            message         TEXT NOT NULL,
            recommendation  TEXT,
            cpic_level      TEXT,
            resolved        INTEGER DEFAULT 0,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS patient_conditions (
            id              TEXT PRIMARY KEY,
            patient_id      TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            name            TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            disease_db_id   INTEGER,
            source          TEXT DEFAULT 'manual',
            confirmed       INTEGER DEFAULT 0,
            notes           TEXT DEFAULT '',
            created_at      TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_patient_conditions_patient ON patient_conditions(patient_id);
    """)
    conn.commit()


# ── Generic CRUD helpers ───────────────────────────────────────────────────────


def _new_id() -> str:
    return str(uuid.uuid4())


def insert_row(table: str, data: dict) -> dict:
    conn = get_conn()
    if "id" not in data:
        data = {"id": _new_id(), **data}
    keys = list(data.keys())
    placeholders = ", ".join("?" for _ in keys)
    cols = ", ".join(keys)
    conn.execute(
        f"INSERT INTO {table} ({cols}) VALUES ({placeholders})",
        [data[k] for k in keys],
    )
    conn.commit()
    return get_row(table, data["id"])


def get_row(table: str, row_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    return dict(row) if row else None


def list_rows(table: str, where: str = "", params: list | None = None) -> list[dict]:
    conn = get_conn()
    sql = f"SELECT * FROM {table}"
    if where:
        sql += f" WHERE {where}"
    rows = conn.execute(sql, params or []).fetchall()
    return [dict(r) for r in rows]


def update_row(table: str, row_id: str, data: dict) -> dict | None:
    if not data:
        return get_row(table, row_id)
    conn = get_conn()
    set_clause = ", ".join(f"{k} = ?" for k in data.keys())
    conn.execute(
        f"UPDATE {table} SET {set_clause} WHERE id = ?",
        [*data.values(), row_id],
    )
    conn.commit()
    return get_row(table, row_id)


def delete_row(table: str, row_id: str) -> bool:
    conn = get_conn()
    cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
    conn.commit()
    return cur.rowcount > 0


# ── Init on import ─────────────────────────────────────────────────────────────
init_db()
