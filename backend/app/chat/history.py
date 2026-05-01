"""Chat history persistence — SQLite at data/chat/history.db.

Tables:
  conversations (id, patient_id, user_id, title, created_at, updated_at)
  messages (id, conversation_id, role, content_type, content, blocks_json, created_at)
"""

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "chat" / "history.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _init_db() -> None:
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                patient_id TEXT,
                user_id TEXT,
                title TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_conv_patient ON conversations(patient_id);
            CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id);

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content_type TEXT NOT NULL DEFAULT 'text',
                content TEXT,
                blocks_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            );
            CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id);
        """)
        conn.commit()


class ChatHistory:
    """Persist and retrieve chat messages."""

    def ensure_conversation(
        self, conversation_id: str, patient_id: str | None = None, user_id: str | None = None
    ) -> str:
        """Create conversation row if it doesn't exist. Returns conversation_id."""
        now = datetime.utcnow().isoformat()
        with _get_conn() as conn:
            existing = conn.execute(
                "SELECT id FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if not existing:
                conn.execute(
                    "INSERT INTO conversations (id, patient_id, user_id, title, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (conversation_id, patient_id, user_id, None, now, now),
                )
                conn.commit()
        return conversation_id

    def save_message(
        self,
        conversation_id: str,
        role: str,
        content: str | None = None,
        blocks: list[dict] | None = None,
        patient_id: str | None = None,
        user_id: str | None = None,
    ) -> str:
        """Save a message to history. Returns message ID."""
        self.ensure_conversation(conversation_id, patient_id, user_id)
        msg_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        content_type = "blocks" if blocks is not None else "text"
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content_type, content, blocks_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    msg_id,
                    conversation_id,
                    role,
                    content_type,
                    content,
                    json.dumps(blocks) if blocks is not None else None,
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            conn.commit()
        return msg_id

    def get_conversation(self, conversation_id: str) -> dict | None:
        """Get conversation with all messages."""
        with _get_conn() as conn:
            conv = conn.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if not conv:
                return None
            msgs = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at",
                (conversation_id,),
            ).fetchall()

        messages = []
        for m in msgs:
            msg = dict(m)
            if msg.get("blocks_json"):
                msg["blocks"] = json.loads(msg["blocks_json"])
            del msg["blocks_json"]
            messages.append(msg)

        result = dict(conv)
        result["messages"] = messages
        return result

    def list_conversations(
        self,
        patient_id: str | None = None,
        user_id: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """List conversations, optionally filtered by patient or user."""
        query = "SELECT * FROM conversations"
        params: list = []
        conditions = []
        if patient_id:
            conditions.append("patient_id = ?")
            params.append(patient_id)
        if user_id:
            conditions.append("user_id = ?")
            params.append(user_id)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)

        with _get_conn() as conn:
            rows = conn.execute(query, params).fetchall()

        return [dict(r) for r in rows]

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and all its messages."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            result = conn.execute(
                "DELETE FROM conversations WHERE id = ?", (conversation_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def update_title(self, conversation_id: str, title: str) -> bool:
        """Update conversation title."""
        with _get_conn() as conn:
            result = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, datetime.utcnow().isoformat(), conversation_id),
            )
            conn.commit()
            return result.rowcount > 0


# Auto-init
_init_db()
