"""Prefetch AlphaFold/RCSB structures for top oncology + drug targets.

Run once after deploy to warm the local data/structures/ cache so the
Designer's /dock action is instant for common targets instead of paying
the fetch cost on first user request.
"""
import asyncio
import sys
from app.designer.structure_fetcher import ensure_structure

# Common drug targets keyed by gene symbol — the resolver maps them to UniProt.
TARGETS = [
    # Oncology kinases
    "EGFR", "KRAS", "BRAF", "ALK", "ABL1", "BTK", "JAK1", "JAK2",
    "MET", "RET", "ROS1", "FLT3", "CDK4", "CDK6", "PI3KCA", "MTOR",
    "AKT1", "PIK3CA", "ATR", "ATM", "PARP1",
    # Targeted therapy
    "ESR1", "AR", "BCL2", "MDM2", "EZH2",
    # Immune oncology
    "PDCD1", "CD274", "CTLA4",
    # Common GPCRs
    "ADRB1", "ADRB2", "DRD2", "HRH1",
    # Transporters
    "SLC6A4", "SLC6A2", "SLC6A3",
    # Inflammation / metabolic
    "PTGS2", "HMGCR", "GLP1R",
    # Tumor suppressors
    "TP53", "BRCA1", "BRCA2",
]


async def main():
    ok = 0
    failed = []
    for gene in TARGETS:
        try:
            path = await ensure_structure(gene)
            if path:
                ok += 1
                print(f"  ✓ {gene}")
            else:
                failed.append(gene)
                print(f"  ✗ {gene}")
        except Exception as e:
            failed.append(f"{gene} ({e})")
            print(f"  ! {gene}: {e}")
    print()
    print(f"Cached {ok}/{len(TARGETS)} structures.")
    if failed:
        print(f"Failed: {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
