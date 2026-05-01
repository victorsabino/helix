"""
PGx Rule Engine — deterministic pharmacogenomics lookups against the CPIC SQLite database.

No LLM involved. Every result is directly traceable to a CPIC guideline row.
"""

import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent.parent.parent / "data" / "cpic" / "cpic.db"

# Phenotype normalization: map common user text → canonical CPIC phenotype names
PHENOTYPE_ALIASES: dict[str, str] = {
    "pm": "Poor Metabolizer",
    "poor": "Poor Metabolizer",
    "poor metabolizer": "Poor Metabolizer",
    "im": "Intermediate Metabolizer",
    "intermediate": "Intermediate Metabolizer",
    "intermediate metabolizer": "Intermediate Metabolizer",
    "nm": "Normal Metabolizer",
    "normal": "Normal Metabolizer",
    "normal metabolizer": "Normal Metabolizer",
    "em": "Normal Metabolizer",   # extensive = normal in CPIC v1.x
    "extensive": "Normal Metabolizer",
    "extensive metabolizer": "Normal Metabolizer",
    "um": "Ultrarapid Metabolizer",
    "ultrarapid": "Ultrarapid Metabolizer",
    "ultra rapid": "Ultrarapid Metabolizer",
    "ultrarapid metabolizer": "Ultrarapid Metabolizer",
    "rm": "Rapid Metabolizer",
    "rapid": "Rapid Metabolizer",
    "rapid metabolizer": "Rapid Metabolizer",
    "likely poor": "Likely Poor Metabolizer",
    "likely poor metabolizer": "Likely Poor Metabolizer",
    "likely intermediate": "Likely Intermediate Metabolizer",
    "likely intermediate metabolizer": "Likely Intermediate Metabolizer",
    "indeterminate": "Indeterminate",
}

CPIC_GUIDELINE_BASE = "https://cpicpgx.org/guidelines/"


def _normalize_phenotype(raw: str) -> str | None:
    if not raw:
        return None
    return PHENOTYPE_ALIASES.get(raw.strip().lower(), raw.strip())


def _row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row)


class PGxRuleEngine:
    """Deterministic pharmacogenomics rule engine.

    Returns exact CPIC recommendations. Zero hallucination risk.
    """

    def __init__(self, db_path: str | Path = DB_PATH):
        self.db_path = Path(db_path)
        self._conn: sqlite3.Connection | None = None

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            self._conn = conn
        return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Public API ─────────────────────────────────────────────────────────────

    def lookup(
        self,
        gene: str,
        drug: str | None = None,
        phenotype: str | None = None,
        diplotype: str | None = None,
    ) -> dict:
        """Look up CPIC recommendation.

        Can search by:
        - gene + drug + phenotype  (most specific)
        - gene + drug              (returns all phenotype recommendations)
        - gene only                (returns all drugs affected)

        Returns a unified dict with 'found' key and structured data.
        """
        gene = (gene or "").strip().upper()
        drug = (drug or "").strip().lower() if drug else None
        phenotype = _normalize_phenotype(phenotype) if phenotype else None

        conn = self._get_conn()

        # If diplotype provided but no phenotype, resolve phenotype from diplotypes table
        if diplotype and not phenotype:
            phenotype = self._phenotype_from_diplotype(gene, diplotype)

        # Build query
        wheres = ["UPPER(r.gene) = ?"]
        params: list[Any] = [gene]

        if drug:
            wheres.append("LOWER(r.drug) = ?")
            params.append(drug)

        if phenotype:
            wheres.append("LOWER(r.phenotype) LIKE ?")
            params.append(f"%{phenotype.lower()}%")

        sql = f"""
            SELECT r.*, p.cpic_level, p.guideline_url, p.guideline_name as pair_guideline_name
            FROM recommendations r
            LEFT JOIN pairs p ON UPPER(p.gene) = UPPER(r.gene) AND LOWER(p.drug) = LOWER(r.drug)
            WHERE {' AND '.join(wheres)}
            ORDER BY
                CASE p.cpic_level WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 WHEN 'D' THEN 4 ELSE 5 END,
                CASE r.classification WHEN 'Strong' THEN 1 WHEN 'Moderate' THEN 2 WHEN 'Optional' THEN 3 ELSE 4 END
            LIMIT 1
        """
        row = conn.execute(sql, params).fetchone()

        if not row:
            return {"found": False, "gene": gene, "drug": drug, "phenotype": phenotype}

        r = _row_to_dict(row)
        return self._format_lookup_result(r, gene, drug, phenotype, diplotype)

    def get_all_affected_drugs(self, gene: str, phenotype: str | None = None) -> list[dict]:
        """Get all drugs affected by a gene (and optionally phenotype).

        Returns list sorted by CPIC level (A first).
        """
        gene = (gene or "").strip().upper()
        phenotype = _normalize_phenotype(phenotype) if phenotype else None

        conn = self._get_conn()

        wheres = ["UPPER(r.gene) = ?"]
        params: list[Any] = [gene]

        if phenotype:
            wheres.append("LOWER(r.phenotype) LIKE ?")
            params.append(f"%{phenotype.lower()}%")

        sql = f"""
            SELECT r.drug, r.phenotype, r.recommendation, r.classification, r.implications,
                   p.cpic_level, p.guideline_url, p.guideline_name
            FROM recommendations r
            LEFT JOIN pairs p ON UPPER(p.gene) = UPPER(r.gene) AND LOWER(p.drug) = LOWER(r.drug)
            WHERE {' AND '.join(wheres)}
              AND r.drug != ''
              AND r.recommendation NOT IN ('', 'No recommendation')
            GROUP BY r.drug, r.phenotype
            ORDER BY
                CASE p.cpic_level WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 WHEN 'D' THEN 4 ELSE 5 END,
                r.drug
        """
        rows = conn.execute(sql, params).fetchall()
        results = []
        for row in rows:
            r = _row_to_dict(row)
            results.append({
                "drug": r["drug"],
                "phenotype": r["phenotype"],
                "recommendation": r["recommendation"],
                "implications": r["implications"],
                "classification": r["classification"],
                "cpic_level": r["cpic_level"],
                "guideline_name": r["guideline_name"] or r.get("pair_guideline_name", ""),
                "guideline_url": r["guideline_url"] or CPIC_GUIDELINE_BASE,
                "citation": {
                    "source": "CPIC",
                    "title": r["guideline_name"] or f"CPIC Guideline for {gene}",
                    "url": r["guideline_url"] or CPIC_GUIDELINE_BASE,
                },
            })
        return results

    def get_gene_info(self, gene: str) -> dict:
        """Get gene info + all known alleles + diplotypes."""
        gene = (gene or "").strip().upper()
        conn = self._get_conn()

        gene_row = conn.execute(
            "SELECT * FROM genes WHERE UPPER(symbol) = ?", (gene,)
        ).fetchone()

        alleles = conn.execute(
            "SELECT name, function, activity_value FROM alleles WHERE UPPER(gene) = ? ORDER BY name",
            (gene,),
        ).fetchall()

        diplos = conn.execute(
            "SELECT diplotype, phenotype, activity_score, ehr_priority FROM diplotypes WHERE UPPER(gene) = ? LIMIT 20",
            (gene,),
        ).fetchall()

        affected_drugs = conn.execute(
            "SELECT DISTINCT drug, cpic_level FROM pairs WHERE UPPER(gene) = ? ORDER BY cpic_level, drug",
            (gene,),
        ).fetchall()

        return {
            "gene": gene,
            "info": _row_to_dict(gene_row) if gene_row else None,
            "alleles": [_row_to_dict(a) for a in alleles],
            "diplotypes_sample": [_row_to_dict(d) for d in diplos],
            "affected_drugs": [_row_to_dict(d) for d in affected_drugs],
        }

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """Full-text search across all recommendations (FTS5)."""
        conn = self._get_conn()

        # Clean query for FTS5
        # FTS5 doesn't support raw phrases with special chars well; wrap multi-word in quotes
        terms = query.strip().split()
        fts_query = " ".join(terms)

        try:
            rows = conn.execute(
                """
                SELECT r.gene, r.drug, r.phenotype, r.recommendation, r.implications,
                       r.classification, p.cpic_level, p.guideline_url, p.guideline_name
                FROM recommendations r
                JOIN recommendations_fts fts ON fts.rowid = r.id
                LEFT JOIN pairs p ON UPPER(p.gene) = UPPER(r.gene) AND LOWER(p.drug) = LOWER(r.drug)
                WHERE recommendations_fts MATCH ?
                ORDER BY rank,
                    CASE p.cpic_level WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 ELSE 4 END
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            # FTS query syntax error — fall back to LIKE
            rows = conn.execute(
                """
                SELECT r.gene, r.drug, r.phenotype, r.recommendation, r.implications,
                       r.classification, p.cpic_level, p.guideline_url, p.guideline_name
                FROM recommendations r
                LEFT JOIN pairs p ON UPPER(p.gene) = UPPER(r.gene) AND LOWER(p.drug) = LOWER(r.drug)
                WHERE r.recommendation LIKE ? OR r.implications LIKE ?
                LIMIT ?
                """,
                (f"%{query}%", f"%{query}%", limit),
            ).fetchall()

        results = []
        for row in rows:
            r = _row_to_dict(row)
            guideline_name = r.get("guideline_name") or f"CPIC Guideline for {r['gene']}"
            guideline_url = r.get("guideline_url") or CPIC_GUIDELINE_BASE
            results.append({
                "found": True,
                "gene": r["gene"],
                "drug": r["drug"],
                "phenotype": r["phenotype"],
                "recommendation": r["recommendation"],
                "implications": r["implications"],
                "classification": r["classification"],
                "cpic_level": r.get("cpic_level"),
                "guideline_name": guideline_name,
                "guideline_url": guideline_url,
                "citation": {
                    "source": "CPIC",
                    "title": guideline_name,
                    "url": guideline_url,
                },
            })
        return results

    def list_genes(self) -> list[str]:
        """Return all gene symbols in the database."""
        conn = self._get_conn()
        rows = conn.execute("SELECT symbol FROM genes ORDER BY symbol").fetchall()
        return [r["symbol"] for r in rows]

    def list_drugs(self) -> list[str]:
        """Return all drug names in the database."""
        conn = self._get_conn()
        rows = conn.execute("SELECT name FROM drugs ORDER BY name").fetchall()
        return [r["name"] for r in rows]

    # ── Private helpers ────────────────────────────────────────────────────────

    def _phenotype_from_diplotype(self, gene: str, diplotype: str) -> str | None:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT phenotype FROM diplotypes WHERE UPPER(gene) = ? AND diplotype = ? LIMIT 1",
            (gene.upper(), diplotype),
        ).fetchone()
        return row["phenotype"] if row else None

    def _format_lookup_result(
        self,
        row: dict,
        gene: str,
        drug: str | None,
        phenotype: str | None,
        diplotype: str | None,
    ) -> dict:
        guideline_name = (
            row.get("pair_guideline_name")
            or row.get("guideline_name")
            or f"CPIC Guideline for {gene}" + (f" and {drug}" if drug else "")
        )
        guideline_url = row.get("guideline_url") or CPIC_GUIDELINE_BASE

        # Extract alternative drugs hint from recommendation text
        alternatives = self._extract_alternatives(row.get("recommendation", ""))

        return {
            "found": True,
            "gene": gene,
            "drug": row.get("drug") or drug,
            "phenotype": row.get("phenotype") or phenotype,
            "diplotype": diplotype,
            "activity_score": row.get("activity_score"),
            "recommendation": row.get("recommendation", ""),
            "implications": row.get("implications", ""),
            "classification": row.get("classification", ""),
            "cpic_level": row.get("cpic_level"),
            "guideline_name": guideline_name,
            "guideline_url": guideline_url,
            "alternatives": alternatives,
            "alternate_drug_available": bool(row.get("alternate_drug_available")),
            "dosing_information": bool(row.get("dosing_information")),
            "population": row.get("population", "general"),
            "citation": {
                "source": "CPIC",
                "title": guideline_name,
                "url": guideline_url,
            },
        }

    @staticmethod
    def _extract_alternatives(recommendation: str) -> list[str]:
        """Heuristically extract alternative drug suggestions from recommendation text."""
        import re
        if not recommendation:
            return []
        # Common patterns: "consider X", "use X", "alternative: X or Y"
        alts: list[str] = []
        patterns = [
            r"consider (?:a |an )?([a-z][a-z\-]+(?:\s[a-z]+)?)",
            r"use ([a-z][a-z\-]+(?:\s[a-z]+)?) (?:at|if|instead|as)",
            r"(?:alternative|alternatives)[:\s]+([a-z][a-z,\s]+)",
        ]
        for pat in patterns:
            matches = re.findall(pat, recommendation.lower())
            alts.extend([m.strip() for m in matches if len(m) > 3])
        # Remove generic words
        stop = {"non", "the", "opioid", "dose", "dosing", "standard", "label"}
        alts = [a for a in alts if a not in stop]
        return list(dict.fromkeys(alts))[:5]   # dedupe, max 5


# ── Smoke tests ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    engine = PGxRuleEngine()

    print("=== Test 1: CYP2D6 + codeine + Poor Metabolizer ===")
    result = engine.lookup("CYP2D6", "codeine", "Poor Metabolizer")
    print(f"  found: {result['found']}")
    print(f"  recommendation: {result.get('recommendation', '')[:150]}")
    print(f"  classification: {result.get('classification')}")
    print(f"  cpic_level: {result.get('cpic_level')}")
    print(f"  alternatives: {result.get('alternatives')}")

    print("\n=== Test 2: CYP2D6 Poor Metabolizer — all affected drugs ===")
    drugs = engine.get_all_affected_drugs("CYP2D6", "Poor Metabolizer")
    print(f"  Found {len(drugs)} drugs")
    for d in drugs[:5]:
        print(f"  [{d['cpic_level']}] {d['drug']}: {d['recommendation'][:80]}")

    print("\n=== Test 3: FTS search 'codeine avoid' ===")
    results = engine.search("codeine avoid", limit=3)
    for r in results:
        print(f"  {r['gene']} / {r['drug']} [{r['phenotype']}]: {r['recommendation'][:80]}")

    print("\n=== Test 4: Gene info CYP2C19 ===")
    info = engine.get_gene_info("CYP2C19")
    print(f"  Alleles: {len(info['alleles'])}, Drugs: {len(info['affected_drugs'])}")
    print(f"  Sample drugs: {[d['drug'] for d in info['affected_drugs'][:5]]}")

    engine.close()
