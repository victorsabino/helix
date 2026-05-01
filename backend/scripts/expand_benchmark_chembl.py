"""Expand the Helix benchmark suite from ChEMBL — clinical-stage compounds.

Goes beyond the hand-curated FDA list and the agent-researched list by
pulling the moving frontier of medicinal chemistry directly from ChEMBL.
For a given UniProt ID, fetches all bioactive compounds with pChEMBL ≥ 6
(IC50 ≤ 1 μM), filters to clinical-stage (max_phase ≥ 1), and writes them
in the same shape benchmark_suite.py uses.

Why ChEMBL not PubMed: ChEMBL has the structured assay data with verified
SMILES + UniProt cross-references; PubMed only has free-text abstracts.
For benchmark generation we need machine-readable inputs, not narrative.

Usage:
  # Pull KRAS G12C clinical-stage compounds
  python scripts/expand_benchmark_chembl.py P01116 --max-phase 1 --top 5

  # Validate a JSON file before appending to benchmark_suite.py
  python scripts/expand_benchmark_chembl.py validate /tmp/chembl_proposals.json

The output is the same shape the existing expand_benchmark_suite.py
validator accepts, so the merge step is shared.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

# ChEMBL REST API base. No auth required, generous rate limits.
CHEMBL_API = "https://www.ebi.ac.uk/chembl/api/data"

# Map UniProt → ChEMBL target_chembl_id. We resolve this on-the-fly so
# users can pass either form.
UNIPROT_TO_CHEMBL_TARGET = "/target.json?target_components__accession={uid}&limit=5"
ACTIVITY_QUERY = (
    "/activity.json?"
    "target_chembl_id={tid}"
    "&standard_type=IC50"
    "&pchembl_value__gte={min_pchembl}"
    "&limit={limit}"
)
MOLECULE_QUERY = "/molecule/{mol_id}.json"


def _get(url: str, timeout: int = 30) -> dict | None:
    """Tiny stdlib JSON GET. Returns None on any failure (graceful degrade)."""
    try:
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "helix-bench/1"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        print(f"WARN: GET {url[:80]} failed: {e}", file=sys.stderr)
        return None


def resolve_chembl_target(uniprot: str) -> str | None:
    """UniProt accession → ChEMBL target_chembl_id."""
    data = _get(CHEMBL_API + UNIPROT_TO_CHEMBL_TARGET.format(uid=uniprot))
    if not data:
        return None
    targets = data.get("targets") or []
    for t in targets:
        if t.get("target_chembl_id"):
            return t["target_chembl_id"]
    return None


def fetch_activities(target_chembl_id: str, min_pchembl: float = 6.0,
                     limit: int = 50) -> list[dict]:
    """Fetch bioactivity rows for a target. Returns list of dicts with at
    least molecule_chembl_id, pchembl_value, standard_value."""
    url = CHEMBL_API + ACTIVITY_QUERY.format(
        tid=target_chembl_id,
        min_pchembl=min_pchembl,
        limit=limit,
    )
    data = _get(url)
    if not data:
        return []
    return data.get("activities") or []


def fetch_molecule(mol_chembl_id: str) -> dict | None:
    """Fetch full molecule record (gives us SMILES, max_phase, name)."""
    return _get(CHEMBL_API + MOLECULE_QUERY.format(mol_id=mol_chembl_id))


def build_entry(mol: dict, target_uniprot: str, target_gene: str | None,
                mech_class: str) -> dict | None:
    """Convert a ChEMBL molecule record into a benchmark suite entry.
    Returns None if the molecule lacks the fields we need."""
    smiles = (mol.get("molecule_structures") or {}).get("canonical_smiles")
    if not smiles:
        return None
    name = (mol.get("pref_name") or mol.get("molecule_chembl_id") or "").lower()
    if not name:
        return None
    max_phase = mol.get("max_phase", 0) or 0
    chembl_id = mol.get("molecule_chembl_id", "")
    return {
        "id": f"{name.replace(' ', '_')[:30]}_{chembl_id.lower()}",
        "target_gene": target_gene or target_uniprot,
        "target_variant": None,
        "drug_name": name,
        "drug_smiles": smiles,
        "mechanism_class": mech_class,
        "indication": mol.get("indication_class") or "",
        # Sane fallbacks — validator will reject if these don't match the SMILES.
        "required_feature_smarts": [],
        "required_feature_labels": [],
        "notes": (
            f"ChEMBL {chembl_id}; max_phase={max_phase}; "
            f"target UniProt {target_uniprot}"
        ),
    }


def auto_smarts_for(smiles: str) -> tuple[list[str], list[str]]:
    """Pick 2 small SMARTS that DEFINITELY match the given drug. We do
    this by enumerating common medicinal-chemistry substructures and
    keeping the first 2 that match — much more reliable than asking an
    LLM to invent them."""
    try:
        from rdkit import Chem
    except Exception:
        return [], []
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return [], []
    # Common drug substructures, ordered most-specific → least-specific
    candidates = [
        ("acrylamide warhead", "[NX3][C](=O)[CH]=[CH2]"),
        ("primary sulfonamide", "[SX4](=O)(=O)[NX3H2]"),
        ("sulfonamide", "[SX4](=O)(=O)[NX3]"),
        ("trifluoromethyl", "C(F)(F)F"),
        ("aryl fluoride", "[F][c]"),
        ("aryl chloride", "[Cl][c]"),
        ("phenol", "[OH][c]"),
        ("aniline", "[NH2][c]"),
        ("pyridine", "c1ccncc1"),
        ("piperidine", "C1CCNCC1"),
        ("piperazine", "N1CCNCC1"),
        ("morpholine", "N1CCOCC1"),
        ("benzene", "c1ccccc1"),
        ("amide (secondary)", "[NX3H1][CX3](=[OX1])"),
        ("amide (tertiary)", "[NX3H0][CX3](=[OX1])"),
        ("carboxyl", "[CX3](=[OX1])[OX2H1]"),
        ("nitrile", "[NX1]#[CX2]"),
        ("ester", "[CX3](=[OX1])[OX2][#6]"),
    ]
    matched: list[tuple[str, str]] = []
    for label, smarts in candidates:
        patt = Chem.MolFromSmarts(smarts)
        if patt is not None and mol.HasSubstructMatch(patt):
            matched.append((label, smarts))
            if len(matched) >= 2:
                break
    smarts_list = [m[1] for m in matched]
    label_list = [m[0] for m in matched]
    return smarts_list, label_list


def cmd_pull(args) -> int:
    print(f"Resolving UniProt {args.uniprot} → ChEMBL …", file=sys.stderr)
    tid = resolve_chembl_target(args.uniprot)
    if not tid:
        print(f"ERROR: could not resolve UniProt {args.uniprot}", file=sys.stderr)
        return 1
    print(f"  → {tid}", file=sys.stderr)

    print(f"Fetching activities (min pChEMBL {args.min_pchembl}) …", file=sys.stderr)
    activities = fetch_activities(tid, min_pchembl=args.min_pchembl, limit=args.fetch)
    if not activities:
        print("no activities returned", file=sys.stderr)
        return 1
    print(f"  {len(activities)} activities", file=sys.stderr)

    # De-duplicate by molecule_chembl_id; preserve order (best first)
    seen: set[str] = set()
    unique_mol_ids: list[str] = []
    for a in activities:
        mid = a.get("molecule_chembl_id")
        if mid and mid not in seen:
            seen.add(mid)
            unique_mol_ids.append(mid)

    print(f"  {len(unique_mol_ids)} unique molecules", file=sys.stderr)

    proposals: list[dict] = []
    # Walk all unique molecules — the suite-level top-N filter happens via
    # the early break below. Slicing here was masking otherwise-valid hits.
    for mid in unique_mol_ids:
        mol = fetch_molecule(mid)
        if not mol:
            continue
        try:
            max_phase = float(mol.get("max_phase") or 0)
        except (TypeError, ValueError):
            max_phase = 0
        if max_phase < args.max_phase:
            continue
        entry = build_entry(mol, args.uniprot, args.gene, args.mech_class)
        if not entry:
            continue
        # Auto-derive SMARTS that we KNOW match
        smarts, labels = auto_smarts_for(entry["drug_smiles"])
        if len(smarts) < 2:
            print(f"  skipped {mid}: no 2 matching SMARTS", file=sys.stderr)
            continue
        entry["required_feature_smarts"] = smarts
        entry["required_feature_labels"] = labels
        proposals.append(entry)
        print(f"  ✓ {entry['drug_name']} ({mid}, phase {max_phase})", file=sys.stderr)
        if len(proposals) >= args.top:
            break

    print(f"\n{len(proposals)} proposals → stdout (pipe to expand_benchmark_suite.py validate)",
          file=sys.stderr)
    print(json.dumps(proposals, indent=2))
    return 0


def cmd_validate(args) -> int:
    """Re-use the existing validator from expand_benchmark_suite.py."""
    from scripts.expand_benchmark_suite import validate_file
    validate_file(args.path)
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Pull ChEMBL clinical-stage benchmarks"
    )
    sub = parser.add_subparsers(dest="cmd")

    p_pull = sub.add_parser("pull", help="Pull from ChEMBL by UniProt accession")
    p_pull.add_argument("uniprot", help="UniProt accession (e.g. P01116)")
    p_pull.add_argument("--gene", help="Gene symbol (e.g. KRAS)", default=None)
    p_pull.add_argument("--mech-class", required=True,
                        help="Mechanism class label, e.g. covalent_kinase")
    p_pull.add_argument("--min-pchembl", type=float, default=6.0)
    p_pull.add_argument("--max-phase", type=int, default=1,
                        help="Minimum clinical phase (0=preclinical, 4=approved)")
    p_pull.add_argument("--fetch", type=int, default=100,
                        help="How many activity rows to fetch")
    p_pull.add_argument("--top", type=int, default=5,
                        help="How many proposals to output")
    p_pull.set_defaults(func=cmd_pull)

    p_val = sub.add_parser("validate", help="Validate a proposals JSON file")
    p_val.add_argument("path")
    p_val.set_defaults(func=cmd_validate)

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
