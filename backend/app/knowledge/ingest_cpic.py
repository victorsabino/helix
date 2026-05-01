"""
CPIC Knowledge Ingestion — builds SQLite database from downloaded CPIC JSON files.

Usage:
    python -m app.knowledge.ingest_cpic
    # or directly:
    python app/knowledge/ingest_cpic.py
"""

import json
import sqlite3
import os
import sys
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent / "data" / "cpic"
DB_PATH = DATA_DIR / "cpic.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS genes (
    symbol TEXT PRIMARY KEY,
    name TEXT,
    cpic_id TEXT,
    pharmgkb_id TEXT,
    chr TEXT,
    url TEXT
);

CREATE TABLE IF NOT EXISTS drugs (
    drugid TEXT PRIMARY KEY,
    name TEXT,
    drugbank_id TEXT,
    rxnorm TEXT,
    cpic_id TEXT,
    url TEXT
);

CREATE TABLE IF NOT EXISTS pairs (
    id INTEGER PRIMARY KEY,
    gene TEXT,
    drug TEXT,
    drugid TEXT,
    guideline_id TEXT,
    guideline_name TEXT,
    guideline_url TEXT,
    cpic_level TEXT,
    pgkb_level TEXT,
    pgx_on_fda_label BOOLEAN,
    cpic_guideline_id TEXT
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY,
    guideline_id TEXT,
    gene TEXT,
    drug TEXT,
    drugid TEXT,
    diplotype TEXT,
    phenotype TEXT,
    activity_score TEXT,
    recommendation TEXT,
    implications TEXT,
    classification TEXT,
    guideline_name TEXT,
    comments TEXT,
    population TEXT,
    alternate_drug_available BOOLEAN,
    dosing_information BOOLEAN
);

CREATE TABLE IF NOT EXISTS alleles (
    id INTEGER PRIMARY KEY,
    gene TEXT,
    name TEXT,
    function TEXT,
    activity_value TEXT,
    frequency REAL,
    pharmgkb_id TEXT
);

CREATE TABLE IF NOT EXISTS diplotypes (
    id INTEGER PRIMARY KEY,
    gene TEXT,
    diplotype TEXT,
    phenotype TEXT,
    activity_score TEXT,
    ehr_priority TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS recommendations_fts USING fts5(
    gene,
    drug,
    phenotype,
    recommendation,
    implications,
    content='recommendations',
    content_rowid='id'
);
"""

GUIDELINE_NAMES = {
    # Well-known guideline IDs -> readable names (best effort from CPIC website)
    # These are constructed from gene+drug during insert when available
}


def _load_json(filename: str) -> list:
    path = DATA_DIR / filename
    with open(path) as f:
        return json.load(f)


def build_cpic_db(db_path: str | Path = DB_PATH, verbose: bool = True) -> str:
    """Build SQLite database from CPIC JSON downloads.

    Returns the path to the created database.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Remove existing DB to rebuild clean
    if db_path.exists():
        db_path.unlink()
        if verbose:
            print(f"Removed existing database at {db_path}")

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    conn.commit()

    if verbose:
        print("Schema created.")

    # ── 1. Genes ──────────────────────────────────────────────────────────────
    genes_raw = _load_json("cpic_genes.json")
    gene_rows = []
    for g in genes_raw:
        gene_rows.append((
            g.get("symbol"),
            g.get("name") or g.get("symbol"),   # name field often absent
            g.get("clinpgxid"),                  # pharmgkb / clinpgx id
            g.get("clinpgxid"),
            g.get("chr"),
            g.get("url") or f"https://cpicpgx.org/gene/{(g.get('symbol') or '').lower()}/",
        ))
    conn.executemany(
        "INSERT OR IGNORE INTO genes VALUES (?,?,?,?,?,?)", gene_rows
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(gene_rows)} genes.")

    # ── 2. Drugs ──────────────────────────────────────────────────────────────
    drugs_raw = _load_json("cpic_drugs.json")
    # drugid map for later joins
    drug_id_to_name: dict[str, str] = {}
    drug_rows = []
    for d in drugs_raw:
        did = d.get("drugid") or ""
        name = d.get("name") or ""
        drug_id_to_name[did] = name
        drug_rows.append((
            did,
            name,
            d.get("drugbankid"),
            d.get("rxnormid"),
            d.get("clinpgxid"),
            d.get("flowchart") or f"https://cpicpgx.org/drug/{name.lower().replace(' ', '-')}/",
        ))
    conn.executemany(
        "INSERT OR IGNORE INTO drugs VALUES (?,?,?,?,?,?)", drug_rows
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(drug_rows)} drugs.")

    # ── 3. Gene-drug pairs ────────────────────────────────────────────────────
    pairs_raw = _load_json("cpic_pairs.json")
    pair_rows = []
    for p in pairs_raw:
        if p.get("removed"):
            continue
        did = p.get("drugid") or ""
        drug_name = drug_id_to_name.get(did, did)
        gene = p.get("genesymbol") or ""
        guideline_id = str(p.get("guidelineid") or "")
        guideline_url = f"https://cpicpgx.org/guidelines/"
        guideline_name = f"CPIC Guideline for {gene} and {drug_name}"
        pair_rows.append((
            p.get("pairid"),
            gene,
            drug_name,
            did,
            guideline_id,
            guideline_name,
            guideline_url,
            p.get("cpiclevel"),
            p.get("clinpgxlevel"),
            bool(p.get("pgxtesting") == "Actionable PGx"),
            guideline_id,
        ))
    conn.executemany(
        "INSERT OR IGNORE INTO pairs VALUES (?,?,?,?,?,?,?,?,?,?,?)", pair_rows
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(pair_rows)} gene-drug pairs.")

    # ── 4. Recommendations ────────────────────────────────────────────────────
    recs_raw = _load_json("cpic_recommendations.json")
    rec_rows = []
    for r in recs_raw:
        did = r.get("drugid") or ""
        drug_name = drug_id_to_name.get(did, did)
        guideline_id = str(r.get("guidelineid") or "")

        # phenotypes and implications are dicts keyed by gene symbol
        phenotypes: dict = r.get("phenotypes") or {}
        implications: dict = r.get("implications") or {}
        activity_scores: dict = r.get("activityscore") or {}
        allele_statuses: dict = r.get("allelestatus") or {}

        # One recommendation can cover multiple genes; expand each
        genes_in_rec = list(phenotypes.keys()) or list(implications.keys())
        if not genes_in_rec:
            # Still insert with empty gene
            genes_in_rec = [""]

        for gene in genes_in_rec:
            phenotype = phenotypes.get(gene, "")
            implication = implications.get(gene, "") if isinstance(implications, dict) else str(implications)
            act_score = activity_scores.get(gene, "")
            diplotype = allele_statuses.get(gene, "")

            # Build guideline name from pairs lookup (best effort)
            guideline_name = f"CPIC Guideline for {gene} and {drug_name}" if gene and drug_name else "CPIC Guideline"

            rec_rows.append((
                r.get("id"),
                guideline_id,
                gene,
                drug_name,
                did,
                diplotype,
                phenotype,
                str(act_score) if act_score else "",
                r.get("drugrecommendation") or "",
                str(implication),
                r.get("classification") or "",
                guideline_name,
                r.get("comments") or "",
                r.get("population") or "general",
                bool(r.get("alternatedrugavailable")),
                bool(r.get("dosinginformation")),
            ))

    conn.executemany(
        "INSERT OR IGNORE INTO recommendations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rec_rows,
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(rec_rows)} recommendations.")

    # ── 5. Alleles ────────────────────────────────────────────────────────────
    alleles_raw = _load_json("cpic_alleles.json")
    allele_rows = []
    for a in alleles_raw:
        freq = a.get("frequency")
        if isinstance(freq, dict):
            # Some alleles have frequency as a dict of population -> value; skip
            freq = None
        allele_rows.append((
            a.get("id"),
            a.get("genesymbol"),
            a.get("name"),
            a.get("clinicalfunctionalstatus") or a.get("functionalstatus"),
            a.get("activityvalue"),
            float(freq) if freq is not None else None,
            None,  # pharmgkb_id not directly in alleles JSON
        ))
    conn.executemany(
        "INSERT OR IGNORE INTO alleles VALUES (?,?,?,?,?,?,?)", allele_rows
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(allele_rows)} alleles.")

    # ── 6. Diplotypes ─────────────────────────────────────────────────────────
    diplos_raw = _load_json("cpic_diplotypes.json")
    diplo_rows = []
    for i, d in enumerate(diplos_raw):
        diplo_rows.append((
            i + 1,
            d.get("genesymbol"),
            d.get("diplotype"),
            d.get("generesult"),        # phenotype / result
            d.get("totalactivityscore"),
            d.get("ehrpriority"),
        ))
    conn.executemany(
        "INSERT OR IGNORE INTO diplotypes VALUES (?,?,?,?,?,?)", diplo_rows
    )
    conn.commit()
    if verbose:
        print(f"  Inserted {len(diplo_rows)} diplotypes.")

    # ── 7. Rebuild FTS index ──────────────────────────────────────────────────
    conn.execute("INSERT INTO recommendations_fts(recommendations_fts) VALUES('rebuild')")
    conn.commit()
    if verbose:
        print("  FTS5 index rebuilt.")

    # ── 8. Create helper indexes ──────────────────────────────────────────────
    conn.executescript("""
        CREATE INDEX IF NOT EXISTS idx_recs_gene ON recommendations(gene);
        CREATE INDEX IF NOT EXISTS idx_recs_drug ON recommendations(drug);
        CREATE INDEX IF NOT EXISTS idx_recs_phenotype ON recommendations(phenotype);
        CREATE INDEX IF NOT EXISTS idx_recs_gene_drug ON recommendations(gene, drug);
        CREATE INDEX IF NOT EXISTS idx_pairs_gene ON pairs(gene);
        CREATE INDEX IF NOT EXISTS idx_pairs_drug ON pairs(drug);
        CREATE INDEX IF NOT EXISTS idx_pairs_level ON pairs(cpic_level);
        CREATE INDEX IF NOT EXISTS idx_alleles_gene ON alleles(gene);
        CREATE INDEX IF NOT EXISTS idx_diplo_gene ON diplotypes(gene);
    """)
    conn.commit()
    conn.close()

    if verbose:
        print(f"\nDatabase built at: {db_path}")
        print(f"Size: {db_path.stat().st_size / 1024 / 1024:.1f} MB")

    return str(db_path)


def run_tests(db_path: str | Path = DB_PATH):
    """Run sanity checks on the built database."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    print("\n=== Test 1: CYP2D6 codeine poor metabolizer ===")
    rows = conn.execute("""
        SELECT gene, drug, phenotype, recommendation, classification
        FROM recommendations
        WHERE gene = 'CYP2D6'
          AND LOWER(drug) = 'codeine'
          AND LOWER(phenotype) LIKE '%poor%'
        LIMIT 3
    """).fetchall()
    for r in rows:
        print(f"  [{r['classification']}] {r['phenotype']}: {r['recommendation'][:120]}")

    print("\n=== Test 2: CYP2C19 clopidogrel poor metabolizer ===")
    rows = conn.execute("""
        SELECT gene, drug, phenotype, recommendation, classification
        FROM recommendations
        WHERE gene = 'CYP2C19'
          AND LOWER(drug) = 'clopidogrel'
          AND LOWER(phenotype) LIKE '%poor%'
        LIMIT 3
    """).fetchall()
    for r in rows:
        print(f"  [{r['classification']}] {r['phenotype']}: {r['recommendation'][:120]}")

    print("\n=== Test 3: Level A gene-drug pairs ===")
    row = conn.execute("""
        SELECT COUNT(*) as cnt FROM pairs WHERE cpic_level = 'A'
    """).fetchone()
    print(f"  Level A pairs: {row['cnt']}")

    print("\n=== Test 4: FTS search 'avoid opioid tramadol' ===")
    rows = conn.execute("""
        SELECT r.gene, r.drug, r.phenotype, r.recommendation
        FROM recommendations r
        JOIN recommendations_fts fts ON fts.rowid = r.id
        WHERE recommendations_fts MATCH 'avoid opioid tramadol'
        LIMIT 3
    """).fetchall()
    for r in rows:
        print(f"  {r['gene']} / {r['drug']} [{r['phenotype']}]: {r['recommendation'][:100]}")

    print("\n=== Summary counts ===")
    for table in ("genes", "drugs", "pairs", "recommendations", "alleles", "diplotypes"):
        cnt = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {cnt:,}")

    conn.close()


if __name__ == "__main__":
    db = build_cpic_db(verbose=True)
    run_tests(db)
