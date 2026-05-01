#!/usr/bin/env bash
# Downloads ClinVar + UniProt data for offline pipeline use, then builds SQLite DBs.
# Run from the repo root: bash scripts/download_data.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

mkdir -p "$REPO_ROOT/data/clinvar" "$REPO_ROOT/data/uniprot"

echo "=== Downloading ClinVar variant_summary (~150 MB compressed) ==="
curl -L --progress-bar -o "$REPO_ROOT/data/clinvar/variant_summary.txt.gz" \
  "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/variant_summary.txt.gz"

echo ""
echo "=== Downloading UniProt Swiss-Prot human entries (~900 KB compressed) ==="
curl -L --progress-bar -o "$REPO_ROOT/data/uniprot/uniprot_human.tsv.gz" \
  "https://rest.uniprot.org/uniprotkb/stream?format=tsv&compressed=true&fields=accession,gene_names,protein_name,length&query=organism_id:9606+AND+reviewed:true"

echo ""
echo "=== Building SQLite databases ==="
cd "$REPO_ROOT"

# Use the venv if present, else fall back to system python3
PYTHON="${REPO_ROOT}/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  PYTHON="python3"
fi

"$PYTHON" -c "from app.pipeline.local_uniprot import build_db; build_db()"
"$PYTHON" -c "from app.pipeline.local_clinvar import build_db; build_db()"

echo ""
echo "=== Verifying test lookups ==="
"$PYTHON" - <<'EOF'
from app.pipeline.local_clinvar import query_variant
from app.pipeline.local_uniprot import resolve_gene

tests = [
    ("COL5A1", "p.Gly874Glu"),
    ("TP53",   "p.Arg175His"),
    ("BRCA1",  "p.Arg1699Trp"),
]
ok = True
for gene, variant in tests:
    acc = resolve_gene(gene)
    cv  = query_variant(gene, variant)
    if acc and cv:
        print(f"  OK  {gene}/{variant} → {acc}, {cv['clinical_significance']}")
    else:
        print(f"  FAIL {gene}/{variant} → UniProt={acc}, ClinVar={cv}")
        ok = False

if ok:
    print("\nAll lookups passed. Pipeline is ready for offline use.")
else:
    print("\nSome lookups failed — check the downloaded files.")
    exit(1)
EOF
