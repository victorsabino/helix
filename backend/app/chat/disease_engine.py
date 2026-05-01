"""Disease lookup engine — backed by ClinVar-derived disease DB.

Provides fast disease name matching across 15,000+ pathogenic conditions
with curated drug guidance for the most clinically actionable ones.
"""
import json
import os
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent.parent.parent / "data" / "diseases" / "diseases.db"


def _normalize(s: str) -> str:
    """Normalize a disease name for fuzzy matching."""
    s = s.lower().strip()
    s = re.sub(r"\s+type\s+\d+[a-z]?$", "", s)
    s = re.sub(r"\s+\d+[a-z]?$", "", s)
    s = re.sub(r"['']", "", s)
    s = re.sub(r"\s+", " ", s)
    return s


# Common synonyms / abbreviations / multilingual → canonical search term
DISEASE_ALIASES: dict[str, str] = {
    "eds": "ehlers-danlos",
    "veds": "ehlers-danlos vascular",
    "heds": "ehlers-danlos hypermobile",
    "pots": "postural orthostatic tachycardia",
    "mcas": "mast cell activation",
    "g6pd": "glucose-6-phosphate dehydrogenase",
    "lqts": "long qt",
    "lqt1": "long qt 1",
    "lqt2": "long qt 2",
    "lqt3": "long qt 3",
    "cf": "cystic fibrosis",
    "scd": "sickle cell",
    "dmd": "duchenne muscular dystrophy",
    "ms": "multiple sclerosis",
    "als": "amyotrophic lateral sclerosis",
    "pku": "phenylketonuria",
    "hd": "huntington disease",
    "mg": "myasthenia gravis",
    "nf1": "neurofibromatosis type 1",
    "vhl": "von hippel-lindau",
    # Spanish
    "anemia falciforme": "sickle cell",
    "fibrosis quística": "cystic fibrosis",
    "fibrosis quistica": "cystic fibrosis",
    "enfermedad de huntington": "huntington",
    # Portuguese
    "anemia falciforme": "sickle cell",
    "fibrose cística": "cystic fibrosis",
    "doença de wilson": "wilson",
    # French
    "drépanocytose": "sickle cell",
    "drepanocytose": "sickle cell",
    "mucoviscidose": "cystic fibrosis",
    "maladie de wilson": "wilson",
}

# Words that need word boundaries (avoid false positives like "ms" matching "schistosomiasis")
WORD_BOUNDARY_TERMS = {
    "eds", "veds", "heds", "pots", "mcas", "g6pd", "lqts", "lqt1", "lqt2", "lqt3",
    "cf", "scd", "dmd", "ms", "als", "pku", "hd", "mg", "nf1", "vhl",
}


class DiseaseEngine:
    """Disease lookup engine — provides detection + drug guidance."""

    def __init__(self):
        self._conn: sqlite3.Connection | None = None

    @property
    def db(self) -> sqlite3.Connection:
        if self._conn is None:
            if not DB_PATH.exists():
                raise FileNotFoundError(
                    f"Disease DB not found at {DB_PATH}. Run: python scripts/build_disease_db.py"
                )
            self._conn = sqlite3.connect(str(DB_PATH))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def detect(self, text: str, limit: int = 3) -> list[dict[str, Any]]:
        """Detect disease mentions in text. Returns up to `limit` matches.

        Strategy:
        1. Aliases (highest precedence — abbreviations like EDS, POTS, MCAS)
        2. Curated diseases (drug guidance) whose normalized name is a substring of text
        3. Common ClinVar diseases (variant_count >= 100) as substring of text
        Longer matches preferred over shorter ones.
        """
        text_lower = text.lower()
        text_normalized = re.sub(r"['']", "", text_lower)
        text_normalized = re.sub(r"\s+", " ", text_normalized)

        seen_ids: set[int] = set()
        scored: list[tuple[int, dict[str, Any]]] = []

        # Step 1: alias matches
        for alias, canonical in DISEASE_ALIASES.items():
            matched = False
            if alias in WORD_BOUNDARY_TERMS:
                if re.search(rf"\b{re.escape(alias)}\b", text_lower):
                    matched = True
            else:
                if alias in text_lower:
                    matched = True
            if matched:
                disease = self.lookup(canonical)
                if disease and disease["id"] not in seen_ids:
                    seen_ids.add(disease["id"])
                    scored.append((1000 + len(alias), disease))

        # Step 2: scan curated diseases
        try:
            curated = self.db.execute(
                "SELECT id, name, normalized_name FROM diseases "
                "WHERE has_drug_guidance = 1 "
                "ORDER BY length(normalized_name) DESC"
            ).fetchall()
            for row in curated:
                if row["id"] in seen_ids:
                    continue
                norm = row["normalized_name"]
                if len(norm) < 5:
                    continue
                if norm in text_normalized:
                    disease = self.lookup(row["name"])
                    if disease and disease["id"] not in seen_ids:
                        seen_ids.add(disease["id"])
                        scored.append((500 + len(norm), disease))
        except Exception:
            pass

        # Step 3: common ClinVar diseases
        try:
            common = self.db.execute(
                "SELECT id, name, normalized_name FROM diseases "
                "WHERE has_drug_guidance = 0 AND variant_count >= 100 "
                "ORDER BY variant_count DESC LIMIT 2000"
            ).fetchall()
            for row in common:
                if len(scored) >= limit * 3:
                    break
                if row["id"] in seen_ids:
                    continue
                norm = row["normalized_name"]
                if len(norm) < 6:
                    continue
                if norm in text_normalized:
                    disease = self.lookup(row["name"])
                    if disease and disease["id"] not in seen_ids:
                        seen_ids.add(disease["id"])
                        scored.append((100 + len(norm), disease))
        except Exception:
            pass

        # Sort by score (highest first)
        scored.sort(key=lambda x: -x[0])
        return [d for _, d in scored[:limit]]

    def lookup(self, name_or_term: str) -> dict[str, Any] | None:
        """Look up a disease by name (fuzzy). Prefers diseases with drug guidance."""
        norm = _normalize(name_or_term)
        if not norm or len(norm) < 3:
            return None

        # Try exact match first
        row = self.db.execute(
            "SELECT * FROM diseases WHERE normalized_name = ? "
            "ORDER BY has_drug_guidance DESC, variant_count DESC LIMIT 1",
            (norm,),
        ).fetchone()

        if not row:
            # Substring match — prefer ones with drug guidance
            row = self.db.execute(
                "SELECT * FROM diseases WHERE normalized_name LIKE ? "
                "ORDER BY has_drug_guidance DESC, variant_count DESC LIMIT 1",
                (f"%{norm}%",),
            ).fetchone()

        if not row:
            return None

        disease = dict(row)

        # Load drug guidance if available
        if disease.get("has_drug_guidance"):
            guidance = self.db.execute(
                "SELECT * FROM drug_guidance WHERE disease_id = ?",
                (disease["id"],),
            ).fetchone()
            if guidance:
                disease["brief"] = guidance["brief"]
                disease["avoid_drugs"] = json.loads(guidance["avoid_drugs"] or "[]")
                disease["safer_drugs"] = json.loads(guidance["safer_drugs"] or "[]")
                disease["management"] = json.loads(guidance["management"] or "[]")

        # Load gene list
        genes = self.db.execute(
            "SELECT gene_symbol FROM disease_genes WHERE disease_id = ? LIMIT 10",
            (disease["id"],),
        ).fetchall()
        disease["genes"] = [g["gene_symbol"] for g in genes]

        return disease

    def stats(self) -> dict[str, int]:
        total = self.db.execute("SELECT COUNT(*) FROM diseases").fetchone()[0]
        with_guidance = self.db.execute(
            "SELECT COUNT(*) FROM diseases WHERE has_drug_guidance = 1"
        ).fetchone()[0]
        return {"total": total, "with_drug_guidance": with_guidance}


# Singleton instance
_engine: DiseaseEngine | None = None


@lru_cache(maxsize=1)
def get_disease_engine() -> DiseaseEngine:
    global _engine
    if _engine is None:
        _engine = DiseaseEngine()
    return _engine
