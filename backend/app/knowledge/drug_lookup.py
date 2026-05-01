"""Drug information from OpenFDA + RxNorm APIs with local SQLite caching."""

import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

CACHE_DB = Path(__file__).parent.parent.parent / "data" / "drugbank" / "drug_cache.db"
CACHE_TTL_DAYS = 30


def _get_conn() -> sqlite3.Connection:
    CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(CACHE_DB))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS drug_info_cache (
            name TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            cached_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS interaction_cache (
            drug_name TEXT PRIMARY KEY,
            data_json TEXT NOT NULL,
            cached_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


class DrugLookup:
    """Drug information from OpenFDA + RxNorm APIs with local caching."""

    def __init__(self):
        _get_conn().close()  # ensure tables exist

    # ── Public API ─────────────────────────────────────────────────────────────

    async def get_drug_info(self, name: str) -> dict | None:
        """Look up drug info. Checks cache first, then OpenFDA API."""
        cached = self._get_cached_info(name)
        if cached is not None:
            return cached

        info = await self._fetch_openfda(name)
        if info:
            self._cache_info(name, info)
        return info

    async def get_interactions(self, drug_name: str) -> list[dict]:
        """Get drug-drug interactions from RxNorm."""
        cached = self._get_cached_interactions(drug_name)
        if cached is not None:
            return cached

        interactions = await self._fetch_rxnorm_interactions(drug_name)
        self._cache_interactions(drug_name, interactions)
        return interactions

    # ── OpenFDA ────────────────────────────────────────────────────────────────

    async def _fetch_openfda(self, name: str) -> dict | None:
        """Fetch drug info from OpenFDA API."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(
                    "https://api.fda.gov/drug/label.json",
                    params={"search": f'generic_name:"{name}"', "limit": 1},
                )
                if r.status_code != 200:
                    # Try brand name fallback
                    r = await client.get(
                        "https://api.fda.gov/drug/label.json",
                        params={"search": f'brand_name:"{name}"', "limit": 1},
                    )
                if r.status_code != 200:
                    return None
                results = r.json().get("results", [])
                if not results:
                    return None
                label = results[0]
                openfda = label.get("openfda", {})
                return {
                    "name": name,
                    "brand_names": openfda.get("brand_name", []),
                    "generic_name": openfda.get("generic_name", []),
                    "rxcui": openfda.get("rxcui", []),
                    "mechanism": _first(label.get("mechanism_of_action"), 500),
                    "indications": _first(label.get("indications_and_usage"), 500),
                    "warnings": _first(label.get("warnings"), 500),
                    "adverse_reactions": _first(label.get("adverse_reactions"), 500),
                    "drug_interactions": _first(label.get("drug_interactions"), 500),
                    "dosage": _first(label.get("dosage_and_administration"), 500),
                    "contraindications": _first(label.get("contraindications"), 500),
                    "pharmacogenomics": label.get("pharmacogenomics", []),
                    "source": "OpenFDA",
                }
        except Exception as e:
            logger.warning("OpenFDA lookup failed for %s: %s", name, e)
            return None

    # ── RxNorm ─────────────────────────────────────────────────────────────────

    async def _fetch_rxnorm_interactions(self, drug_name: str) -> list[dict]:
        """Fetch drug-drug interactions from RxNorm API."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                # Step 1: Get RxCUI
                r = await client.get(
                    "https://rxnav.nlm.nih.gov/REST/rxcui.json",
                    params={"name": drug_name},
                )
                rxcui_list = r.json().get("idGroup", {}).get("rxnormId", [])
                if not rxcui_list:
                    return []
                rxcui = rxcui_list[0]

                # Step 2: Get interactions
                r = await client.get(
                    "https://rxnav.nlm.nih.gov/REST/interaction/interaction.json",
                    params={"rxcui": rxcui},
                )
                pairs = []
                for group in r.json().get("interactionTypeGroup", []):
                    for itype in group.get("interactionType", []):
                        for pair in itype.get("interactionPair", []):
                            desc = pair.get("description", "")
                            severity = pair.get("severity", "N/A")
                            drugs = [
                                c.get("minConceptItem", {}).get("name", "")
                                for c in pair.get("interactionConcept", [])
                            ]
                            other = [d for d in drugs if d.lower() != drug_name.lower()]
                            if other:
                                pairs.append({
                                    "drug": other[0],
                                    "severity": severity,
                                    "description": desc[:300],
                                })
                return pairs
        except Exception as e:
            logger.warning("RxNorm lookup failed for %s: %s", drug_name, e)
            return []

    # ── Cache helpers ──────────────────────────────────────────────────────────

    def _get_cached_info(self, name: str) -> dict | None:
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT data_json, cached_at FROM drug_info_cache WHERE name = ?",
                (name.lower(),),
            ).fetchone()
        if not row:
            return None
        cached_at = datetime.fromisoformat(row["cached_at"])
        if datetime.utcnow() - cached_at > timedelta(days=CACHE_TTL_DAYS):
            return None  # expired
        return json.loads(row["data_json"])

    def _cache_info(self, name: str, data: dict) -> None:
        with _get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO drug_info_cache (name, data_json, cached_at) VALUES (?, ?, ?)",
                (name.lower(), json.dumps(data), datetime.utcnow().isoformat()),
            )
            conn.commit()

    def _get_cached_interactions(self, drug_name: str) -> list[dict] | None:
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT data_json, cached_at FROM interaction_cache WHERE drug_name = ?",
                (drug_name.lower(),),
            ).fetchone()
        if not row:
            return None
        cached_at = datetime.fromisoformat(row["cached_at"])
        if datetime.utcnow() - cached_at > timedelta(days=CACHE_TTL_DAYS):
            return None
        return json.loads(row["data_json"])

    def _cache_interactions(self, drug_name: str, data: list) -> None:
        with _get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO interaction_cache (drug_name, data_json, cached_at) VALUES (?, ?, ?)",
                (drug_name.lower(), json.dumps(data), datetime.utcnow().isoformat()),
            )
            conn.commit()


# ── Util ───────────────────────────────────────────────────────────────────────

def _first(field: list | None, maxlen: int = 500) -> str:
    if not field:
        return ""
    return (field[0] or "")[:maxlen]
