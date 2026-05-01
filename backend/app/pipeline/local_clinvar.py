"""Local ClinVar database built from NCBI variant_summary.txt.gz."""
import gzip
import os
import re
import sqlite3

_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "clinvar")
DB_PATH = os.path.join(_DIR, "clinvar.db")
SUMMARY_PATH = os.path.join(_DIR, "variant_summary.txt.gz")

# Map ClinSigSimple integer to rough score (used as tiebreaker; exact sig used for score_map)
_SCORE_MAP = {
    "Pathogenic": 0.99,
    "Likely pathogenic": 0.90,
    "Pathogenic/Likely pathogenic": 0.95,
    "Uncertain significance": 0.50,
    "Likely benign": 0.10,
    "Benign": 0.01,
    "Benign/Likely benign": 0.05,
}

# Review-status rank (higher = better evidence)
_REVIEW_RANK = {
    "practice guideline": 4,
    "reviewed by expert panel": 3,
    "criteria provided, multiple submitters, no conflicts": 2,
    "criteria provided, single submitter": 1,
    "criteria provided, conflicting interpretations": 1,
    "no assertion criteria provided": 0,
    "no assertion provided": 0,
}


def build_db() -> None:
    """Build SQLite DB from ClinVar variant_summary.txt.gz.

    Only loads GRCh38 rows (deduplicated per AlleleID) to keep the DB lean.
    Indexed on GeneSymbol and Name for fast lookups.
    """
    if not os.path.exists(SUMMARY_PATH):
        raise FileNotFoundError(f"ClinVar summary not found: {SUMMARY_PATH}")

    os.makedirs(_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript("""
        DROP TABLE IF EXISTS variants;
        CREATE TABLE variants (
            allele_id      INTEGER PRIMARY KEY,
            gene_symbol    TEXT,
            name           TEXT,
            clinical_sig   TEXT,
            review_status  TEXT,
            num_submitters INTEGER,
            phenotype_list TEXT,
            variation_id   INTEGER,
            rcv_accession  TEXT,
            chromosome     TEXT,
            start          INTEGER,
            ref_allele_vcf TEXT,
            alt_allele_vcf TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_gene ON variants(gene_symbol);
        CREATE INDEX IF NOT EXISTS idx_name ON variants(name);
    """)

    WANT_ASSEMBLY = "GRCh38"
    batch = []
    BATCH_SIZE = 10_000

    print("Parsing ClinVar variant_summary.txt.gz …")
    with gzip.open(SUMMARY_PATH, "rt", encoding="utf-8", errors="replace") as f:
        header = f.readline().lstrip("#").strip().split("\t")
        col = {name: i for i, name in enumerate(header)}

        for lineno, line in enumerate(f, start=2):
            parts = line.rstrip("\n").split("\t")
            if len(parts) < len(col):
                continue
            if parts[col["Assembly"]] != WANT_ASSEMBLY:
                continue

            def g(name: str) -> str:
                return parts[col[name]] if col.get(name) is not None else ""

            try:
                num_sub = int(g("NumberSubmitters"))
            except ValueError:
                num_sub = 0
            try:
                start_pos = int(g("Start"))
            except ValueError:
                start_pos = 0
            try:
                var_id = int(g("VariationID"))
            except ValueError:
                var_id = 0
            try:
                allele_id = int(g("AlleleID"))
            except ValueError:
                continue

            batch.append((
                allele_id,
                g("GeneSymbol"),
                g("Name"),
                g("ClinicalSignificance"),
                g("ReviewStatus"),
                num_sub,
                g("PhenotypeList"),
                var_id,
                g("RCVaccession").split("|")[0],
                g("Chromosome"),
                start_pos,
                g("ReferenceAlleleVCF"),
                g("AlternateAlleleVCF"),
            ))

            if len(batch) >= BATCH_SIZE:
                cur.executemany(
                    "INSERT OR REPLACE INTO variants VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()

        if batch:
            cur.executemany(
                "INSERT OR REPLACE INTO variants VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                batch,
            )

    conn.commit()
    count = cur.execute("SELECT COUNT(*) FROM variants").fetchone()[0]
    conn.close()
    print(f"ClinVar DB built: {count:,} rows → {DB_PATH}")


def _best_row(rows: list[sqlite3.Row]) -> sqlite3.Row:
    """Pick the row with the highest review rank, then most submitters."""
    def rank(r: sqlite3.Row) -> tuple:
        return (
            _REVIEW_RANK.get(r["review_status"], 0),
            r["num_submitters"],
        )
    return max(rows, key=rank)


def query_variant(gene: str, variant: str) -> dict | None:
    """Query local ClinVar DB for a variant.

    Args:
        gene:    Gene symbol, e.g. "COL5A1"
        variant: HGVS-style amino acid change, e.g. "p.Gly874Glu" or "Gly874Glu"

    Returns dict with clinical_significance, review_status, phenotype_list,
    variation_id, accession, pathogenicity_score; or None if not found.
    """
    if not os.path.exists(DB_PATH):
        return None

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Normalise: strip "p." prefix
    clean = variant.lstrip("p.").lstrip("p.")
    # "Gly874Glu" → also try "p.Gly874Glu" in the Name column
    search_terms = [clean, f"p.{clean}"]

    rows: list[sqlite3.Row] = []

    # Strategy 1: exact substring match in Name for this gene
    for term in search_terms:
        cur.execute(
            "SELECT * FROM variants WHERE gene_symbol=? AND name LIKE ?",
            (gene, f"%{term}%"),
        )
        rows = cur.fetchall()
        if rows:
            break

    # Strategy 2: match by position number extracted from variant
    if not rows:
        pos_match = re.search(r"\d+", clean)
        if pos_match:
            pos = pos_match.group()
            cur.execute(
                "SELECT * FROM variants WHERE gene_symbol=? AND name LIKE ?",
                (gene, f"%{pos}%"),
            )
            rows = cur.fetchall()

    conn.close()

    if not rows:
        return None

    row = _best_row(rows)
    clin_sig = row["clinical_sig"] or "Unknown"
    pathogenicity_score = _SCORE_MAP.get(clin_sig, 0.50)

    return {
        "clinical_significance": clin_sig,
        "review_status": row["review_status"],
        "phenotype_list": row["phenotype_list"],
        "variation_id": row["variation_id"],
        "accession": row["rcv_accession"],
        "pathogenicity_score": pathogenicity_score,
        "name": row["name"],
    }
