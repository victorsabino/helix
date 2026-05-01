"""
SQLite projects database.

Tables: projects, project_patients, project_molecules,
        notebook_entries, project_files, project_references
"""

import sqlite3
import uuid
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "projects.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

FILES_DIR = Path(__file__).parent.parent.parent / "data" / "project_files"
FILES_DIR.mkdir(parents=True, exist_ok=True)


# ── Connection ─────────────────────────────────────────────────────────────────

def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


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
        CREATE TABLE IF NOT EXISTS projects (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            gene        TEXT DEFAULT '',
            variant     TEXT DEFAULT '',
            description TEXT DEFAULT '',
            status      TEXT DEFAULT 'active',
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS project_patients (
            project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            patient_id  TEXT NOT NULL,
            added_at    TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (project_id, patient_id)
        );

        CREATE TABLE IF NOT EXISTS project_molecules (
            id                  TEXT PRIMARY KEY,
            project_id          TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            smiles              TEXT NOT NULL,
            name                TEXT DEFAULT '',
            source              TEXT DEFAULT 'discovery',
            binding_affinity    REAL,
            qed_score           REAL,
            sa_score            REAL,
            mol_weight          REAL,
            admet_profile       TEXT,
            mechanism_hypothesis TEXT,
            interactions        TEXT,
            status              TEXT DEFAULT 'saved',
            decision_reason     TEXT DEFAULT '',
            pipeline_run_id     TEXT DEFAULT '',
            created_at          TEXT DEFAULT (datetime('now')),
            updated_at          TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS notebook_entries (
            id          TEXT PRIMARY KEY,
            project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            entry_type  TEXT DEFAULT 'note',
            title       TEXT DEFAULT '',
            content     TEXT DEFAULT '',
            metadata    TEXT,
            author      TEXT DEFAULT '',
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS project_files (
            id                  TEXT PRIMARY KEY,
            project_id          TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            notebook_entry_id   TEXT,
            filename            TEXT NOT NULL,
            original_name       TEXT NOT NULL,
            content_type        TEXT DEFAULT '',
            file_size           INTEGER DEFAULT 0,
            description         TEXT DEFAULT '',
            uploaded_at         TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS project_references (
            id          TEXT PRIMARY KEY,
            project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            ref_type    TEXT DEFAULT 'url',
            ref_id      TEXT DEFAULT '',
            title       TEXT DEFAULT '',
            url         TEXT DEFAULT '',
            notes       TEXT DEFAULT '',
            added_at    TEXT DEFAULT (datetime('now'))
        );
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


def list_rows(table: str, where: str = "", params: list | None = None, order: str = "") -> list[dict]:
    conn = get_conn()
    sql = f"SELECT * FROM {table}"
    if where:
        sql += f" WHERE {where}"
    if order:
        sql += f" ORDER BY {order}"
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


def execute_raw(sql: str, params: list | None = None) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(sql, params or []).fetchall()
    return [dict(r) for r in rows]


def execute_write(sql: str, params: list | None = None) -> int:
    conn = get_conn()
    cur = conn.execute(sql, params or [])
    conn.commit()
    return cur.rowcount


# ── Init on import ─────────────────────────────────────────────────────────────
init_db()
