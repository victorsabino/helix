"""Molecule library — save, track, and manage drug candidates across runs.

Persistent SQLite storage for bookmarked molecules with status tracking.
"""
import os
import sqlite3
import uuid
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "molecule_library.db")


def _get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def _init():
    db = _get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS saved_molecules (
            id TEXT PRIMARY KEY,
            gene TEXT NOT NULL,
            variant TEXT NOT NULL,
            pipeline_run_id TEXT,
            smiles TEXT NOT NULL,
            name TEXT,
            binding_affinity REAL,
            qed_score REAL,
            sa_score REAL,
            mol_weight REAL,
            logp REAL,
            admet_profile TEXT,          -- JSON
            mechanism_hypothesis TEXT,
            interactions TEXT,           -- JSON
            status TEXT DEFAULT 'saved', -- saved, reviewing, synthesis, testing, active, rejected
            notes TEXT DEFAULT '',
            tags TEXT DEFAULT '',        -- comma-separated
            patient_id TEXT,             -- link to patient if applicable
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_mol_gene ON saved_molecules(gene);
        CREATE INDEX IF NOT EXISTS idx_mol_status ON saved_molecules(status);
        CREATE INDEX IF NOT EXISTS idx_mol_patient ON saved_molecules(patient_id);
    """)
    db.close()


_init()


def save_molecule(
    gene: str, variant: str, smiles: str,
    name: str = "", binding_affinity: float = 0,
    qed_score: float = 0, sa_score: float = 0,
    mol_weight: float = 0, logp: float = 0,
    admet_profile: dict | None = None,
    mechanism_hypothesis: str = "",
    interactions: dict | None = None,
    pipeline_run_id: str = "",
    patient_id: str = "",
    notes: str = "",
    tags: str = "",
) -> dict:
    import json
    mol_id = str(uuid.uuid4())
    db = _get_db()
    db.execute("""
        INSERT INTO saved_molecules
        (id, gene, variant, pipeline_run_id, smiles, name, binding_affinity,
         qed_score, sa_score, mol_weight, logp, admet_profile,
         mechanism_hypothesis, interactions, status, notes, tags, patient_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        mol_id, gene, variant, pipeline_run_id, smiles, name, binding_affinity,
        qed_score, sa_score, mol_weight, logp,
        json.dumps(admet_profile) if admet_profile else None,
        mechanism_hypothesis,
        json.dumps(interactions) if interactions else None,
        "saved", notes, tags, patient_id,
    ))
    db.commit()
    db.close()
    return {"id": mol_id, "status": "saved"}


def list_molecules(
    gene: str = "", status: str = "", patient_id: str = "",
    limit: int = 50
) -> list[dict]:
    import json
    db = _get_db()
    conditions = []
    params = []
    if gene:
        conditions.append("gene = ?")
        params.append(gene)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if patient_id:
        conditions.append("patient_id = ?")
        params.append(patient_id)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = db.execute(
        f"SELECT * FROM saved_molecules {where} ORDER BY created_at DESC LIMIT ?",
        params + [limit]
    ).fetchall()
    db.close()

    results = []
    for r in rows:
        d = dict(r)
        if d.get("admet_profile"):
            try: d["admet_profile"] = json.loads(d["admet_profile"])
            except: pass
        if d.get("interactions"):
            try: d["interactions"] = json.loads(d["interactions"])
            except: pass
        results.append(d)
    return results


def update_molecule(mol_id: str, **kwargs) -> dict | None:
    db = _get_db()
    allowed = {"status", "notes", "tags", "mechanism_hypothesis"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return None
    updates["updated_at"] = datetime.utcnow().isoformat()
    sets = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [mol_id]
    db.execute(f"UPDATE saved_molecules SET {sets} WHERE id = ?", vals)
    db.commit()
    row = db.execute("SELECT * FROM saved_molecules WHERE id = ?", (mol_id,)).fetchone()
    db.close()
    return dict(row) if row else None


def get_molecule(mol_id: str) -> dict | None:
    import json
    db = _get_db()
    row = db.execute("SELECT * FROM saved_molecules WHERE id = ?", (mol_id,)).fetchone()
    db.close()
    if not row:
        return None
    d = dict(row)
    if d.get("admet_profile"):
        try: d["admet_profile"] = json.loads(d["admet_profile"])
        except: pass
    if d.get("interactions"):
        try: d["interactions"] = json.loads(d["interactions"])
        except: pass
    return d


def delete_molecule(mol_id: str) -> bool:
    db = _get_db()
    cur = db.execute("DELETE FROM saved_molecules WHERE id = ?", (mol_id,))
    db.commit()
    db.close()
    return cur.rowcount > 0


def get_stats() -> dict:
    db = _get_db()
    total = db.execute("SELECT COUNT(*) FROM saved_molecules").fetchone()[0]
    by_status = {}
    for row in db.execute("SELECT status, COUNT(*) as cnt FROM saved_molecules GROUP BY status"):
        by_status[row["status"]] = row["cnt"]
    by_gene = {}
    for row in db.execute("SELECT gene, COUNT(*) as cnt FROM saved_molecules GROUP BY gene ORDER BY cnt DESC LIMIT 10"):
        by_gene[row["gene"]] = row["cnt"]
    db.close()
    return {"total": total, "by_status": by_status, "by_gene": by_gene}
