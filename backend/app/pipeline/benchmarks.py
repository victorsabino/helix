"""Known drug benchmarking — validates the docking pipeline.

If known drugs don't score correctly, our results can't be trusted.
This module docks published drugs against their targets using experimental
co-crystal structures and compares to known affinities.
"""
import logging
import os

from app.pipeline.layer4_scoring import dock_molecule, compute_scores

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "structures", "pdb_experimental")

# Known drugs with experimental binding data
# Sources: PDB co-crystal structures, published Ki/Kd/IC50
KNOWN_DRUGS = {
    "TP53": {
        "receptor_pdb": os.path.join(DATA_DIR, "2VUK_protein.pdb"),
        "receptor_pdbqt": os.path.join(DATA_DIR, "2VUK_protein.pdbqt"),
        # Pocket center from chain A Y220C cavity residues (CYS220, LEU145, PHE109, VAL147, LEU257)
        "pocket_center": (96.45, 91.81, -41.03),
        "pocket_radius": 20.0,
        "drugs": [
            {
                "name": "PhiKan083",
                "smiles": "CNCc1ccc2[nH]c3ccc(CC)cc3c2c1",
                "known_kd_uM": 150.0,
                "expected_vina_range": (-8.0, -5.0),
                "source": "PDB 2VUK, Boeckler et al. 2008",
            },
            {
                "name": "PhiKan5196 (fluorinated)",
                "smiles": "CNCc1ccc2[nH]c3ccc(CC)c(F)c3c2c1",
                "known_kd_uM": 42.0,
                "expected_vina_range": (-9.0, -5.5),
                "source": "PDB 5G4M",
            },
            {
                "name": "APR-246 (MQ active form)",
                "smiles": "O=C1C=CC2CCN1CC2",
                "known_kd_uM": None,  # Covalent binder
                "expected_vina_range": (-6.0, -3.0),
                "source": "Bykov et al. Cell Death Dis 2018",
                "note": "Covalent binder to Cys277 — Vina can't model covalent bonds",
            },
            {
                "name": "Nutlin-3a (MDM2 inhibitor, negative control)",
                "smiles": "COc1ccc(C2=NC(c3ccc(Cl)cc3)C(c3ccc(Cl)cc3)N2C(=O)N2CCCC2)cc1",
                "known_kd_uM": None,
                "expected_vina_range": (-7.0, -4.0),
                "source": "Negative control — targets MDM2-p53 interaction, not p53 directly",
                "note": "Should NOT score exceptionally well against p53 core domain",
            },
        ],
    },
    "EGFR": {
        "receptor_pdb": os.path.join(DATA_DIR, "1M17.pdb"),
        "pocket_center": None,  # Will be extracted from ligand
        "pocket_radius": 20.0,
        "drugs": [
            {
                "name": "Erlotinib",
                "smiles": "C#Cc1cccc(Nc2ncnc3cc(OCCOC)c(OCCOC)cc23)c1",
                "known_kd_uM": 0.002,  # 2 nM
                "expected_vina_range": (-11.0, -7.0),
                "source": "PDB 1M17",
            },
            {
                "name": "Gefitinib",
                "smiles": "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1",
                "known_kd_uM": 0.033,
                "expected_vina_range": (-10.0, -6.5),
                "source": "EGFR kinase inhibitor",
            },
        ],
    },
}


def _extract_ligand_center(pdb_path: str) -> tuple[float, float, float] | None:
    """Extract ligand center from PDB HETATM records."""
    xs, ys, zs = [], [], []
    skip = {"HOH", "SO4", "GOL", "EDO", "PEG", "ACE", "NH2", "ZN", "MG", "CA", "CL", "NA"}
    try:
        with open(pdb_path) as f:
            for line in f:
                if line.startswith("HETATM"):
                    resname = line[17:20].strip()
                    if resname not in skip:
                        xs.append(float(line[30:38]))
                        ys.append(float(line[38:46]))
                        zs.append(float(line[46:54]))
    except Exception:
        return None
    if xs:
        return (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs))
    return None


async def run_benchmark(target: str = "TP53") -> dict:
    """Run benchmark for a target. Returns detailed results.

    Returns:
        {
            "target": str,
            "receptor": str,
            "pocket_center": tuple,
            "results": [
                {
                    "name": str,
                    "smiles": str,
                    "vina_score": float,
                    "expected_range": tuple,
                    "within_range": bool,
                    "scores": dict,  # full RDKit + ADMET scores
                }
            ],
            "validation_passed": bool,
            "summary": str,
        }
    """
    from rdkit import Chem

    config = KNOWN_DRUGS.get(target)
    if not config:
        return {"error": f"No benchmark data for target: {target}"}

    receptor_pdb = config["receptor_pdb"]
    pocket_center = config.get("pocket_center")

    # Extract pocket from co-crystal if not specified
    if pocket_center is None and os.path.exists(receptor_pdb.replace("_protein.pdb", ".pdb")):
        pocket_center = _extract_ligand_center(receptor_pdb.replace("_protein.pdb", ".pdb"))

    if not os.path.exists(receptor_pdb):
        return {"error": f"Receptor PDB not found: {receptor_pdb}"}

    results = []
    for drug in config["drugs"]:
        mol = Chem.MolFromSmiles(drug["smiles"])
        if mol is None:
            results.append({"name": drug["name"], "error": "Invalid SMILES"})
            continue

        # Dock against the known binding pocket
        vina_score = dock_molecule(mol, receptor_pdb, pocket_center=pocket_center, pocket_radius=config.get("pocket_radius", 20.0))

        # Full scoring
        scores = compute_scores(drug["smiles"], receptor_pdb)

        # Check if within expected range
        lo, hi = drug["expected_vina_range"]
        within = lo <= (vina_score or 0) <= hi if vina_score is not None else False

        results.append({
            "name": drug["name"],
            "smiles": drug["smiles"],
            "vina_score": vina_score,
            "expected_range": drug["expected_vina_range"],
            "within_range": within,
            "known_kd_uM": drug.get("known_kd_uM"),
            "source": drug.get("source"),
            "note": drug.get("note"),
            "qed": scores.get("qed_score"),
            "sa_score": scores.get("sa_score"),
        })

    # Validation: at least the primary drug (first entry) should be within range
    primary = results[0] if results else None
    passed = primary is not None and primary.get("within_range", False)

    scored_drugs = [r for r in results if r.get("vina_score") is not None]
    if scored_drugs:
        best = min(scored_drugs, key=lambda x: x["vina_score"])
        summary = (
            f"{'PASS' if passed else 'FAIL'}: {target} benchmark. "
            f"Primary drug ({primary['name']}): {primary.get('vina_score')} kcal/mol "
            f"(expected {primary['expected_range']}). "
            f"Best: {best['name']} at {best['vina_score']} kcal/mol."
        )
    else:
        summary = f"FAIL: No drugs could be docked against {target}"

    return {
        "target": target,
        "receptor": receptor_pdb,
        "pocket_center": pocket_center,
        "results": results,
        "validation_passed": passed,
        "summary": summary,
    }


async def run_all_benchmarks() -> dict:
    """Run benchmarks for all available targets."""
    all_results = {}
    for target in KNOWN_DRUGS:
        all_results[target] = await run_benchmark(target)
    return all_results
