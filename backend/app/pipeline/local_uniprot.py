"""Local UniProt database built from Swiss-Prot human TSV."""
import gzip
import os
import sqlite3

_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "uniprot")
DB_PATH = os.path.join(_DIR, "uniprot.db")
TSV_PATH = os.path.join(_DIR, "uniprot_human.tsv.gz")


def build_db() -> None:
    """Build SQLite DB from UniProt TSV (accession, gene_names, protein_name, length)."""
    if not os.path.exists(TSV_PATH):
        raise FileNotFoundError(f"UniProt TSV not found: {TSV_PATH}")

    os.makedirs(_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript("""
        DROP TABLE IF EXISTS proteins;
        CREATE TABLE proteins (
            accession    TEXT PRIMARY KEY,
            gene_names   TEXT,
            protein_name TEXT,
            length       INTEGER,
            primary_gene TEXT   -- first / canonical gene name, uppercase
        );
        CREATE INDEX IF NOT EXISTS idx_primary_gene ON proteins(primary_gene);
    """)

    batch = []
    BATCH_SIZE = 5_000

    print("Parsing UniProt human TSV …")
    with gzip.open(TSV_PATH, "rt", encoding="utf-8", errors="replace") as f:
        header = f.readline()  # consume header line
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            accession, gene_names, protein_name, length_str = parts[:4]
            try:
                length = int(length_str)
            except ValueError:
                length = 0
            # Primary gene = first whitespace-delimited token
            primary_gene = gene_names.split()[0].upper() if gene_names.strip() else ""
            batch.append((accession, gene_names, protein_name, length, primary_gene))
            if len(batch) >= BATCH_SIZE:
                cur.executemany(
                    "INSERT OR REPLACE INTO proteins VALUES (?,?,?,?,?)", batch
                )
                batch.clear()

    if batch:
        cur.executemany(
            "INSERT OR REPLACE INTO proteins VALUES (?,?,?,?,?)", batch
        )

    conn.commit()
    count = cur.execute("SELECT COUNT(*) FROM proteins").fetchone()[0]
    conn.close()
    print(f"UniProt DB built: {count:,} rows → {DB_PATH}")


def resolve_gene(gene: str) -> str | None:
    """Resolve gene symbol to primary UniProt accession.

    Tries exact primary-gene match first, then a substring search across all
    gene_names (space-separated list in the TSV).

    Returns the accession string, or None if not found.
    """
    if not os.path.exists(DB_PATH):
        return None

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    upper = gene.upper()

    # Strategy 1: exact primary gene match
    cur.execute("SELECT accession FROM proteins WHERE primary_gene=?", (upper,))
    row = cur.fetchone()
    if row:
        conn.close()
        return row["accession"]

    # Strategy 2: gene symbol anywhere in gene_names field
    cur.execute(
        "SELECT accession FROM proteins WHERE gene_names LIKE ?",
        (f"% {upper} %",),
    )
    row = cur.fetchone()
    if not row:
        # edge case: gene at the start or end of the field
        cur.execute(
            "SELECT accession FROM proteins WHERE gene_names LIKE ? OR gene_names LIKE ?",
            (f"{upper} %", f"% {upper}"),
        )
        row = cur.fetchone()

    conn.close()
    return row["accession"] if row else None
