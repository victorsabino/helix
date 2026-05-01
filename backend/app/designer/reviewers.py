"""Specialized reviewer subagents for the Designer.

Each reviewer takes a molecule (SMILES) + goal context and returns a
structured JSON report: {score 0-100, findings: [...], recommendation}.

Four reviewers:
  - pharma:    drug-likeness, PK/PD assumptions, Lipinski, QED
  - safety:    ADMET flags, hERG, DILI, AMES, reactive groups
  - synthesis: synthetic accessibility (SA score), bad rings, strategic bonds
  - novelty:   similarity to known drugs, scaffold novelty

The reviewers are designed to run in parallel (asyncio.gather) and return
within a few seconds each. They use RDKit for deterministic structural
checks and the local LLM only as a last-mile synthesizer for the narrative.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Silence RDKit's C++ logger output (deprecation + parse-error spam) — we
# pin to the classic AllChem Morgan API deliberately and handle invalid
# SMILES explicitly via _safe_mol.
try:
    from rdkit import RDLogger
    RDLogger.DisableLog("rdApp.warning")
except Exception:
    pass


def _safe_mol(smiles: str):
    try:
        from rdkit import Chem
        return Chem.MolFromSmiles(smiles)
    except Exception:
        return None


def _compute_basic(smiles: str) -> dict[str, Any]:
    """Return a dict of RDKit-computed properties. Empty on failure."""
    mol = _safe_mol(smiles)
    if mol is None:
        return {}
    try:
        from rdkit.Chem import Descriptors, QED, Crippen, Lipinski, AllChem
        return {
            "mw": round(Descriptors.MolWt(mol), 1),
            "logp": round(Crippen.MolLogP(mol), 2),
            "hbd": int(Lipinski.NumHDonors(mol)),
            "hba": int(Lipinski.NumHAcceptors(mol)),
            "tpsa": round(Descriptors.TPSA(mol), 1),
            "rotatable": int(Lipinski.NumRotatableBonds(mol)),
            "rings": int(mol.GetRingInfo().NumRings()),
            "qed": round(QED.qed(mol), 3),
            "heavy_atoms": mol.GetNumHeavyAtoms(),
            "mol": mol,
            "fp": AllChem.GetMorganFingerprintAsBitVect(mol, 2, 1024),
        }
    except Exception as e:
        logger.debug("basic props failed: %s", e)
        return {}


# ─── PHARMA REVIEWER ─────────────────────────────────────────────────────────

async def review_pharma(smiles: str, goal: dict | None = None) -> dict[str, Any]:
    p = _compute_basic(smiles)
    if not p:
        return _empty_report("pharma", "Could not parse molecule")

    findings: list[dict] = []
    score = 100

    # Lipinski
    viol = 0
    if p["mw"] > 500:
        viol += 1
        findings.append({
            "severity": "medium",
            "text": f"MW {p['mw']} > 500 (Lipinski violation)",
        })
    if p["logp"] > 5:
        viol += 1
        findings.append({
            "severity": "medium",
            "text": f"logP {p['logp']} > 5 (Lipinski violation)",
        })
    if p["hbd"] > 5:
        viol += 1
        findings.append({"severity": "medium", "text": f"HBD {p['hbd']} > 5"})
    if p["hba"] > 10:
        viol += 1
        findings.append({"severity": "medium", "text": f"HBA {p['hba']} > 10"})

    score -= 10 * viol

    if p["tpsa"] > 140:
        findings.append({
            "severity": "medium",
            "text": f"TPSA {p['tpsa']} > 140 (poor oral absorption risk)",
        })
        score -= 8
    elif p["tpsa"] < 20:
        findings.append({
            "severity": "low",
            "text": f"TPSA {p['tpsa']} < 20 (may cross BBB — confirm intent)",
        })

    if p["rotatable"] > 10:
        findings.append({
            "severity": "medium",
            "text": f"{p['rotatable']} rotatable bonds (Veber flex limit)",
        })
        score -= 8

    if p["qed"] < 0.35:
        findings.append({
            "severity": "high",
            "text": f"QED {p['qed']:.2f} — low drug-likeness",
        })
        score -= 15
    elif p["qed"] > 0.6:
        findings.append({
            "severity": "low",
            "text": f"QED {p['qed']:.2f} — good drug-likeness",
        })

    score = max(0, min(100, score))
    rec = (
        "Excellent pharmacokinetic profile."
        if score >= 80
        else "Acceptable with caveats — see findings."
        if score >= 55
        else "Significant PK concerns — redesign recommended."
    )
    return {
        "reviewer": "pharma",
        "score": score,
        "findings": findings,
        "recommendation": rec,
        "properties": {
            k: p[k] for k in ["mw", "logp", "hbd", "hba", "tpsa", "qed", "rotatable"]
        },
    }


# ─── SAFETY REVIEWER ─────────────────────────────────────────────────────────

# Basic substructure alerts for common toxicophores (simplified PAINS/BRENK).
TOXICOPHORE_SMARTS = [
    ("[N+](=O)[O-]", "nitro", "high"),
    ("N=[N+]=[N-]", "azide", "high"),
    ("[CX3](=O)[CX3](=O)", "1,2-dicarbonyl", "medium"),
    ("[CX3](=O)Cl", "acid chloride", "high"),
    ("[#6][F,Cl,Br,I][F,Cl,Br,I][F,Cl,Br,I]", "polyhalide", "medium"),
    ("c1ccc2c(c1)OC=C2", "benzofuran", "low"),
    ("[#6]=[#6][#6]=[#6][#6]=[#6][#6]=[#6]", "polyene", "medium"),
]


async def review_safety(smiles: str, goal: dict | None = None) -> dict[str, Any]:
    p = _compute_basic(smiles)
    if not p:
        return _empty_report("safety", "Could not parse molecule")

    findings: list[dict] = []
    score = 100

    try:
        from rdkit import Chem
        mol = p["mol"]
        for smarts, label, sev in TOXICOPHORE_SMARTS:
            patt = Chem.MolFromSmarts(smarts)
            if patt and mol.HasSubstructMatch(patt):
                findings.append({
                    "severity": sev,
                    "text": f"Reactive/alert substructure: {label}",
                })
                score -= 20 if sev == "high" else 10 if sev == "medium" else 5
    except Exception as e:
        logger.debug("safety smarts scan failed: %s", e)

    # Lipophilicity-driven hERG liability proxy
    if p["logp"] > 4 and p["mw"] > 400:
        findings.append({
            "severity": "medium",
            "text": "High logP + high MW — hERG binding risk elevated",
        })
        score -= 12

    # Basic amine + lipophilic → hERG liability (rough heuristic)
    try:
        from rdkit import Chem
        basic_amine = Chem.MolFromSmarts("[NX3;H2,H1,H0;!$(NC=O);!$(N=*)]")
        if basic_amine and p["mol"].HasSubstructMatch(basic_amine) and p["logp"] > 3.5:
            findings.append({
                "severity": "low",
                "text": "Basic amine + logP > 3.5 — possible hERG concern",
            })
            score -= 5
    except Exception:
        pass

    if not findings:
        findings.append({"severity": "low", "text": "No structural alerts detected"})

    score = max(0, min(100, score))
    rec = (
        "No major safety alerts."
        if score >= 85
        else "Review flagged substructures before advancing."
        if score >= 60
        else "Multiple safety concerns — structural revision required."
    )
    return {
        "reviewer": "safety",
        "score": score,
        "findings": findings,
        "recommendation": rec,
    }


# ─── SYNTHESIS REVIEWER ───────────────────────────────────────────────────────

async def review_synthesis(smiles: str, goal: dict | None = None) -> dict[str, Any]:
    p = _compute_basic(smiles)
    if not p:
        return _empty_report("synthesis", "Could not parse molecule")

    findings: list[dict] = []
    score = 100
    sa = None

    try:
        from rdkit import RDConfig
        import os
        import sys
        sys.path.append(os.path.join(RDConfig.RDContribDir, "SA_Score"))
        import sascorer
        sa = round(sascorer.calculateScore(p["mol"]), 2)
    except Exception as e:
        logger.debug("SA score failed: %s", e)

    if sa is not None:
        if sa >= 6.0:
            findings.append({
                "severity": "high",
                "text": f"SA score {sa}/10 — synthesis very hard",
            })
            score -= 30
        elif sa >= 4.5:
            findings.append({
                "severity": "medium",
                "text": f"SA score {sa}/10 — moderately complex synthesis",
            })
            score -= 15
        else:
            findings.append({
                "severity": "low",
                "text": f"SA score {sa}/10 — readily synthesizable",
            })

    # Ring systems
    if p["rings"] > 5:
        findings.append({
            "severity": "medium",
            "text": f"{p['rings']} ring systems — expect multi-step synthesis",
        })
        score -= 8

    if p["heavy_atoms"] > 50:
        findings.append({
            "severity": "medium",
            "text": f"{p['heavy_atoms']} heavy atoms — large scaffold, high cost",
        })
        score -= 10

    # Strained / small rings
    try:
        from rdkit import Chem
        small_ring = Chem.MolFromSmarts("[R3,R4]")
        if small_ring and p["mol"].HasSubstructMatch(small_ring):
            findings.append({
                "severity": "low",
                "text": "Contains 3- or 4-membered ring (strain)",
            })
    except Exception:
        pass

    score = max(0, min(100, score))
    rec = (
        "Straightforward to synthesize."
        if score >= 80
        else "Reasonable but plan on multi-step route."
        if score >= 55
        else "Synthetic route likely long and expensive — consider simpler scaffold."
    )
    return {
        "reviewer": "synthesis",
        "score": score,
        "findings": findings,
        "recommendation": rec,
        "sa_score": sa,
    }


# ─── NOVELTY REVIEWER ─────────────────────────────────────────────────────────

# Compare against a small set of canonical drug scaffolds to estimate novelty.
# In production this would query DrugBank/ChEMBL, but for the designer's
# interactive feedback loop a local fingerprint similarity against the
# starter drug set is sufficient.
_STARTER_FPS_CACHE: list[tuple[str, Any]] | None = None


def _load_starter_fps() -> list[tuple[str, Any]]:
    global _STARTER_FPS_CACHE
    if _STARTER_FPS_CACHE is not None:
        return _STARTER_FPS_CACHE
    try:
        import os
        import sqlite3
        from rdkit import Chem
        from rdkit.Chem import AllChem
        db = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "data", "drugs", "fda_starters.db",
        )
        if not os.path.exists(db):
            _STARTER_FPS_CACHE = []
            return _STARTER_FPS_CACHE
        con = sqlite3.connect(db)
        fps: list[tuple[str, Any]] = []
        for name, smi in con.execute("SELECT name, smiles FROM starters"):
            m = Chem.MolFromSmiles(smi)
            if m is not None:
                fps.append((name, AllChem.GetMorganFingerprintAsBitVect(m, 2, 1024)))
        con.close()
        _STARTER_FPS_CACHE = fps
    except Exception as e:
        logger.debug("starter FP cache load failed: %s", e)
        _STARTER_FPS_CACHE = []
    return _STARTER_FPS_CACHE


async def review_novelty(smiles: str, goal: dict | None = None) -> dict[str, Any]:
    p = _compute_basic(smiles)
    if not p or p.get("fp") is None:
        return _empty_report("novelty", "Could not parse molecule")

    findings: list[dict] = []
    score = 100
    top_sims: list[tuple[str, float]] = []

    try:
        from rdkit import DataStructs
        fp = p["fp"]
        for name, other_fp in _load_starter_fps():
            sim = DataStructs.TanimotoSimilarity(fp, other_fp)
            if sim > 0.0:
                top_sims.append((name, round(sim, 3)))
        top_sims.sort(key=lambda x: x[1], reverse=True)
        top_sims = top_sims[:5]
    except Exception as e:
        logger.debug("novelty compare failed: %s", e)

    if top_sims:
        max_sim = top_sims[0][1]
        if max_sim >= 0.85:
            findings.append({
                "severity": "high",
                "text": f"Very similar to known drug '{top_sims[0][0]}' (Tanimoto {max_sim})",
            })
            # Drop below 55 so the "redesign" recommendation fires. A 1.0
            # Tanimoto (exact match) should never be labelled "modest novelty".
            score -= 60
        elif max_sim >= 0.7:
            findings.append({
                "severity": "medium",
                "text": f"Close analog of '{top_sims[0][0]}' (Tanimoto {max_sim})",
            })
            score -= 20
        elif max_sim >= 0.5:
            findings.append({
                "severity": "low",
                "text": f"Moderate similarity to '{top_sims[0][0]}' (Tanimoto {max_sim})",
            })
            score -= 8
        else:
            findings.append({
                "severity": "low",
                "text": f"Novel scaffold (best match '{top_sims[0][0]}' only {max_sim})",
            })
    else:
        findings.append({
            "severity": "low",
            "text": "No reference set available for comparison",
        })

    score = max(0, min(100, score))
    rec = (
        "Structurally novel — potential IP advantage."
        if score >= 80
        else "Modest novelty — consider scaffold hopping."
        if score >= 55
        else "Too close to existing IP — redesign."
    )
    return {
        "reviewer": "novelty",
        "score": score,
        "findings": findings,
        "recommendation": rec,
        "nearest": [{"name": n, "similarity": s} for n, s in top_sims],
    }


def _empty_report(reviewer: str, reason: str) -> dict[str, Any]:
    return {
        "reviewer": reviewer,
        "score": 0,
        "findings": [{"severity": "high", "text": reason}],
        "recommendation": "Cannot evaluate this molecule.",
    }


REVIEWERS = {
    "pharma": review_pharma,
    "safety": review_safety,
    "synthesis": review_synthesis,
    "novelty": review_novelty,
}


async def run_reviews(
    smiles: str,
    reviewers: list[str] | None = None,
    goal: dict | None = None,
) -> list[dict[str, Any]]:
    """Run the requested reviewers in parallel and return their reports."""
    names = reviewers or list(REVIEWERS.keys())
    tasks = [REVIEWERS[n](smiles, goal) for n in names if n in REVIEWERS]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    out: list[dict[str, Any]] = []
    for name, res in zip([n for n in names if n in REVIEWERS], results):
        if isinstance(res, Exception):
            out.append(_empty_report(name, f"Reviewer crashed: {res}"))
        else:
            out.append(res)
    return out
