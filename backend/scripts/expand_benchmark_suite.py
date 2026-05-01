"""Expand the Helix benchmark suite via subagent research.

The 12 hand-curated entries in BENCHMARK_SUITE are not enough to detect
target-class overfitting at scale. This script outputs a research prompt
template that you can hand to N parallel Opus / Sonnet subagents — each
agent picks a different therapy area + mechanism class, researches an
FDA-approved drug + its primary target, validates the SMILES against
PubChem (in spirit; the agent itself just has to declare a verifiable
source), and proposes a new benchmark entry in the same shape as
BENCHMARK_SUITE.

The script does NOT call any LLM directly. It produces:
  1. Five research-task prompts (one per area), printed to stdout
  2. A merge helper that takes a JSON file of agent responses, validates
     every entry with RDKit, and prints them as Python source code ready
     to paste into benchmark_suite.py

This keeps the LLM call out-of-band — the user runs the agents however
they want (in Claude Code, via the API, via brain.db's recall, whatever)
and feeds the result back here for validation.

Why not call subagents directly from this script?
- This module runs inside the FastAPI backend env which doesn't have
  Anthropic SDK / Claude Code agent tools available.
- Decoupling the research step from the validation step lets you reuse
  the validator for *any* source of new entries — agent output, manual
  curation, DrugBank dumps, ChEMBL queries.

Usage:
  # 1. Print the 5 research prompts
  python scripts/expand_benchmark_suite.py prompts

  # 2. After the agents reply, save their JSON to /tmp/agent_responses.json
  #    and validate + format:
  python scripts/expand_benchmark_suite.py validate /tmp/agent_responses.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from textwrap import dedent

# Make app.* importable from the backend root
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


# The 5 research areas — chosen to cover gaps in the current suite.
# Each area asks for ONE drug-target pair, FDA-approved, with a specific
# mechanism class so we get diversity not duplication. The current suite
# is heavy on kinases — these areas pull in the under-represented classes.
RESEARCH_AREAS: list[dict] = [
    {
        "area_id": "ion_channel_blocker",
        "asked_for": "An FDA-approved sodium or calcium ion-channel blocker (anticonvulsant or antiarrhythmic) — examples include lamotrigine, lacosamide, flecainide, but pick something NOT in the existing 12.",
        "mechanism_class": "ion_channel",
    },
    {
        "area_id": "antiviral_polymerase",
        "asked_for": "An FDA-approved direct-acting antiviral targeting a viral polymerase or protease — examples sofosbuvir, oseltamivir, nirmatrelvir, remdesivir.",
        "mechanism_class": "antiviral",
    },
    {
        "area_id": "nuclear_receptor",
        "asked_for": "An FDA-approved nuclear receptor modulator — SERM, SERD, glucocorticoid, androgen receptor, PPAR-gamma. Examples: tamoxifen, fulvestrant, dexamethasone, enzalutamide, pioglitazone.",
        "mechanism_class": "nuclear_receptor",
    },
    {
        "area_id": "antibacterial_dna_gyrase",
        "asked_for": "An FDA-approved antibacterial drug with a defined molecular target (NOT a beta-lactam — those have unstable ring chemistry). Examples: ciprofloxacin (DNA gyrase), linezolid (23S ribosome), trimethoprim (DHFR), rifampin (RNA pol).",
        "mechanism_class": "antibiotic",
    },
    {
        "area_id": "metabolic_enzyme",
        "asked_for": "An FDA-approved drug targeting a metabolic enzyme — DPP-4, SGLT2, HMG-CoA reductase, xanthine oxidase, ACE2. Examples: sitagliptin, empagliflozin, atorvastatin, allopurinol.",
        "mechanism_class": "enzyme_inhibitor",
    },
]


PROMPT_TEMPLATE = dedent("""
    You are researching one entry for a drug-discovery benchmark suite.
    Your job: pick ONE FDA-approved drug matching the area below and return
    a single JSON object that the validator can parse.

    AREA:
        {asked_for}

    MECHANISM CLASS (use this exact string): {mechanism_class}

    REQUIREMENTS for the entry:
    1. The drug must be FDA-approved (not in trial). Cite a real PubChem CID
       or DrugBank ID in the `notes` field.
    2. Provide the canonical SMILES from PubChem. The validator will run
       Chem.MolFromSmiles on it; if it doesn't parse, the entry is rejected.
    3. Provide the primary target *gene symbol* (HGNC). The structure_fetcher
       must be able to resolve it via UniProt (most well-known targets work).
    4. Provide 2 SMARTS patterns that match key pharmacophore features in
       the drug. Each SMARTS will be tested against the drug itself with
       Chem.MolFromSmiles(smiles).HasSubstructMatch(Chem.MolFromSmarts(p)).
       If either fails to match, the entry is rejected.
    5. Provide a one-sentence `notes` field with brand name + mechanism + a
       PubChem CID or DrugBank ID for traceability.
    6. Do NOT pick any drug already in the existing suite (sotorasib,
       osimertinib, ibrutinib, imatinib, vemurafenib, palbociclib, lisinopril,
       loratadine, losartan, sertraline, donepezil, celecoxib).

    Return EXACTLY this JSON shape (no prose, no markdown fences):
    {{
      "id": "<short_snake_case_id>",
      "target_gene": "<HGNC symbol>",
      "target_variant": null,
      "drug_name": "<lowercase drug name>",
      "drug_smiles": "<canonical SMILES from PubChem>",
      "mechanism_class": "{mechanism_class}",
      "indication": "<one-line indication>",
      "required_feature_smarts": ["<smarts1>", "<smarts2>"],
      "required_feature_labels": ["<label1>", "<label2>"],
      "notes": "<brand name; mechanism; PubChem CID or DrugBank ID>"
    }}

    Pick well — your entry will be benchmarked against every future Helix
    platform version, so a careful choice is more valuable than a quick one.
""").strip()


def print_prompts(target_count: int = 5) -> None:
    """Print N research prompts to stdout — one per area."""
    areas = RESEARCH_AREAS[:target_count]
    print(f"# {len(areas)} research prompts for benchmark expansion")
    print(f"# Run each in a separate Opus / Sonnet subagent and collect")
    print(f"# the JSON responses into a single file:")
    print(f"#   [")
    print(f"#     {{...response 1...}},")
    print(f"#     {{...response 2...}},")
    print(f"#     ...")
    print(f"#   ]")
    print(f"# Then run: python scripts/expand_benchmark_suite.py validate <file>")
    print()
    for i, area in enumerate(areas, 1):
        print(f"# ─── prompt {i}/{len(areas)} — area={area['area_id']} ───")
        print(PROMPT_TEMPLATE.format(**area))
        print()
        print()


def validate_entry(entry: dict, existing_ids: set[str]) -> tuple[bool, str]:
    """Run RDKit validation on a proposed entry. Returns (ok, error_message)."""
    from rdkit import Chem

    required_fields = [
        "id", "target_gene", "drug_name", "drug_smiles",
        "mechanism_class", "required_feature_smarts",
    ]
    for f in required_fields:
        if f not in entry or entry[f] is None or entry[f] == "":
            return False, f"missing or empty field: {f}"

    if entry["id"] in existing_ids:
        return False, f"duplicate id: {entry['id']}"

    mol = Chem.MolFromSmiles(entry["drug_smiles"])
    if mol is None:
        return False, f"SMILES does not parse: {entry['drug_smiles']}"

    feats = entry["required_feature_smarts"]
    if not isinstance(feats, list) or len(feats) == 0:
        return False, "required_feature_smarts must be a non-empty list"

    for sm in feats:
        patt = Chem.MolFromSmarts(sm)
        if patt is None:
            return False, f"SMARTS does not parse: {sm}"
        if not mol.HasSubstructMatch(patt):
            return False, f"SMARTS does not match the drug itself: {sm}"

    return True, ""


def validate_file(path: str) -> None:
    """Validate every entry in a JSON file and print pasteable Python source."""
    if not os.path.exists(path):
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        sys.exit(1)

    with open(path) as f:
        try:
            payload = json.load(f)
        except json.JSONDecodeError as e:
            print(f"ERROR: not valid JSON: {e}", file=sys.stderr)
            sys.exit(1)

    if not isinstance(payload, list):
        print(f"ERROR: expected a JSON array of entries", file=sys.stderr)
        sys.exit(1)

    from app.designer.benchmark_suite import BENCHMARK_SUITE
    existing_ids = {b["id"] for b in BENCHMARK_SUITE}

    accepted: list[dict] = []
    rejected: list[tuple[dict, str]] = []
    for entry in payload:
        ok, err = validate_entry(entry, existing_ids)
        if ok:
            accepted.append(entry)
            existing_ids.add(entry["id"])
        else:
            rejected.append((entry, err))

    print(f"# {len(accepted)} accepted, {len(rejected)} rejected", file=sys.stderr)
    for entry, err in rejected:
        print(f"  REJECTED {entry.get('id','<no id>')}: {err}", file=sys.stderr)

    if not accepted:
        sys.exit(1)

    # Print as pasteable Python source for benchmark_suite.py
    print("# ─── new entries to append to BENCHMARK_SUITE ───")
    for entry in accepted:
        print("    {")
        print(f'        "id": {json.dumps(entry["id"])},')
        print(f'        "target_gene": {json.dumps(entry["target_gene"])},')
        print(f'        "target_variant": {json.dumps(entry.get("target_variant"))},')
        print(f'        "drug_name": {json.dumps(entry["drug_name"])},')
        print(f'        "drug_smiles": {json.dumps(entry["drug_smiles"])},')
        print(f'        "mechanism_class": {json.dumps(entry["mechanism_class"])},')
        print(f'        "indication": {json.dumps(entry.get("indication", ""))},')
        feats = json.dumps(entry["required_feature_smarts"])
        print(f'        "required_feature_smarts": {feats},')
        labels = json.dumps(entry.get("required_feature_labels", []))
        print(f'        "required_feature_labels": {labels},')
        print(f'        "notes": {json.dumps(entry.get("notes", ""))},')
        print("    },")


def main():
    parser = argparse.ArgumentParser(
        description="Expand the Helix benchmark suite via subagent research"
    )
    sub = parser.add_subparsers(dest="cmd")

    p_prompts = sub.add_parser("prompts", help="Print research prompts to stdout")
    p_prompts.add_argument("--n", type=int, default=5, help="How many prompts to print")

    p_validate = sub.add_parser("validate", help="Validate an agent-response JSON file")
    p_validate.add_argument("path", help="JSON file containing a list of proposed entries")

    args = parser.parse_args()
    if args.cmd == "prompts":
        print_prompts(args.n)
    elif args.cmd == "validate":
        validate_file(args.path)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
