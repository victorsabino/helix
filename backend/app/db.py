"""Database connection pool using asyncpg.

Falls back gracefully to in-memory mode if Postgres is unavailable.
"""
import logging

logger = logging.getLogger(__name__)

_pool = None
_db_available = False


async def get_pool():
    """Return the asyncpg connection pool, or None if DB unavailable."""
    global _pool, _db_available
    if _pool is not None:
        return _pool
    if not _db_available:
        return None
    return _pool


async def init_db():
    """Create tables if not exist. Safe to call on startup; will no-op if Postgres unavailable."""
    global _pool, _db_available

    try:
        import asyncpg
        from app.config import settings

        dsn = settings.DATABASE_URL.replace("+asyncpg", "")
        _pool = await asyncpg.create_pool(dsn, min_size=2, max_size=10, command_timeout=5)

        async with _pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS pipeline_runs (
                    id TEXT PRIMARY KEY,
                    status TEXT DEFAULT 'pending',
                    current_layer INT DEFAULT 0,
                    current_step TEXT DEFAULT '',
                    gene TEXT NOT NULL,
                    variant TEXT NOT NULL,
                    results JSONB,
                    variant_data JSONB,
                    protein_data JSONB,
                    pocket_data JSONB,
                    mutation_impact JSONB,
                    pharmacophore JSONB,
                    error TEXT,
                    created_at TIMESTAMPTZ DEFAULT now(),
                    completed_at TIMESTAMPTZ
                )
            """)

        _db_available = True
        logger.info("Postgres connected and pipeline_runs table ready.")

    except Exception as e:
        _db_available = False
        _pool = None
        logger.warning("Postgres unavailable (%s) — falling back to in-memory job store.", e)


async def db_update_job(job_id: str, **kwargs):
    """Update a pipeline_runs row. No-op if DB not available."""
    import json

    pool = await get_pool()
    if pool is None:
        return

    # Serialize dict/list values as JSON strings for JSONB columns
    jsonb_cols = {"results", "variant_data", "protein_data", "pocket_data", "mutation_impact", "pharmacophore"}
    processed = {}
    for k, v in kwargs.items():
        if k in jsonb_cols and v is not None:
            processed[k] = json.dumps(v) if not isinstance(v, str) else v
        else:
            processed[k] = v

    keys = list(processed.keys())
    values = list(processed.values())
    set_clause = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(keys))

    async with pool.acquire() as conn:
        await conn.execute(
            f"UPDATE pipeline_runs SET {set_clause} WHERE id = $1",
            job_id, *values,
        )


async def db_insert_job(job_id: str, gene: str, variant: str):
    """Insert a new pipeline_runs row. No-op if DB not available."""
    pool = await get_pool()
    if pool is None:
        return

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO pipeline_runs (id, gene, variant, status, current_layer, current_step)
            VALUES ($1, $2, $3, 'pending', 0, '')
            ON CONFLICT (id) DO NOTHING
            """,
            job_id, gene, variant,
        )


async def db_get_job(job_id: str) -> dict | None:
    """Fetch a pipeline_runs row by id. Returns None if DB not available or row missing."""
    import json

    pool = await get_pool()
    if pool is None:
        return None

    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM pipeline_runs WHERE id = $1", job_id)
        if row is None:
            return None
        d = dict(row)
        # Parse JSONB columns
        for col in ("results", "variant_data", "protein_data", "pocket_data", "mutation_impact", "pharmacophore"):
            if isinstance(d.get(col), str):
                try:
                    d[col] = json.loads(d[col])
                except Exception:
                    pass
        return d
