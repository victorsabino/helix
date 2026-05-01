"""Off-target prediction — assess selectivity against common anti-targets.

Uses:
1. ADMET-AI predictions (already computed by layer4_scoring) for hERG, CYP,
   AMES, DILI, ClinTox, Carcinogens, etc.
2. RDKit FilterCatalog for structural alerts (PAINS, Brenk).
3. Composite scoring that balances binding affinity, safety, and drug-likeness.

All functions are pure / synchronous — call them directly from async code or
in an executor.  They do NOT re-run ADMET-AI (which is slow); they consume the
dict already produced by layer4_scoring.score_molecule().
"""
from __future__ import annotations

from typing import Literal

from rdkit import Chem
from rdkit.Chem import Descriptors, QED


# ---------------------------------------------------------------------------
# Safety thresholds
# Each key matches an ADMET-AI output key.  All ADMET-AI classifier outputs
# are probabilities in [0, 1] where 1 = positive (bad) class.
# ---------------------------------------------------------------------------

SAFETY_THRESHOLDS: dict[str, dict] = {
    # Cardiotoxicity
    "hERG": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "hERG cardiotoxicity (QT prolongation risk)",
    },
    # Mutagenicity / genotoxicity
    "AMES": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "AMES mutagenicity",
    },
    # Liver toxicity
    "DILI": {
        "max": 0.5,
        "warning": 0.7,
        "critical": 0.9,
        "label": "Drug-induced liver injury (DILI)",
    },
    # Clinical toxicity (FDA label black-box / withdrawal data)
    "ClinTox": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "Clinical toxicity (FDA adverse events)",
    },
    # Carcinogenicity
    "Carcinogens_Lagunin": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "Carcinogenicity",
    },
    # Drug–drug interaction via CYP inhibition
    "CYP3A4_Veith": {
        "max": 0.5,
        "warning": 0.7,
        "critical": 0.9,
        "label": "CYP3A4 inhibition (major drug interaction risk)",
    },
    "CYP2D6_Veith": {
        "max": 0.5,
        "warning": 0.7,
        "critical": 0.9,
        "label": "CYP2D6 inhibition (narrow therapeutic index drugs)",
    },
    "CYP2C9_Veith": {
        "max": 0.5,
        "warning": 0.7,
        "critical": 0.9,
        "label": "CYP2C9 inhibition (warfarin / NSAIDs interaction risk)",
    },
    # Skin
    "Skin_Reaction": {
        "max": 0.4,
        "warning": 0.6,
        "critical": 0.8,
        "label": "Skin sensitization / contact dermatitis",
    },
    # Nuclear receptor activity (endocrine disruption signals)
    "NR-AR": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "Androgen receptor agonism (endocrine disruption)",
    },
    "NR-ER": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "Estrogen receptor agonism (endocrine disruption)",
    },
    # Stress-response (genotoxicity surrogate)
    "SR-p53": {
        "max": 0.3,
        "warning": 0.5,
        "critical": 0.7,
        "label": "p53 pathway activation (DNA damage signal)",
    },
}

# CYP keys that represent drug-interaction risk
_CYP_KEYS = {"CYP3A4_Veith", "CYP2D6_Veith", "CYP2C9_Veith", "CYP1A2_Veith", "CYP2C19_Veith"}


# ---------------------------------------------------------------------------
# 1. Safety profile from ADMET predictions
# ---------------------------------------------------------------------------

def assess_safety_profile(admet_profile: dict) -> dict:
    """Evaluate safety from ADMET-AI prediction dictionary.

    Args:
        admet_profile: dict returned by ADMETModel.predict() for a single SMILES,
                       or the 'admet' sub-dict already stored on a molecule record.

    Returns:
        {
            "overall_safety": "safe" | "caution" | "concern" | "reject",
            "flags": list of flag dicts,
            "n_flags": int,
            "safe_properties": list[str],
            "drug_interaction_risk": "low" | "moderate" | "high",
        }
    """
    flags: list[dict] = []
    safe_properties: list[str] = []
    cyp_flags = 0

    for key, thresholds in SAFETY_THRESHOLDS.items():
        value = admet_profile.get(key)
        if value is None:
            continue  # property not predicted

        value = float(value)
        label = thresholds["label"]

        if value >= thresholds["critical"]:
            level = "critical"
            action = f"High probability of {label}. Strongly recommend redesign."
        elif value >= thresholds["warning"]:
            level = "warning"
            action = f"Elevated risk of {label}. Monitor closely; consider structural modification."
        elif value > thresholds["max"]:
            level = "flag"
            action = f"Borderline {label}. Acceptable but bears watching."
        else:
            safe_properties.append(key)
            continue

        flag = {
            "property": key,
            "value": round(value, 3),
            "level": level,
            "label": label,
            "action": action,
        }
        flags.append(flag)
        if key in _CYP_KEYS:
            cyp_flags += 1

    # Overall safety rating
    n_critical = sum(1 for f in flags if f["level"] == "critical")
    n_warning = sum(1 for f in flags if f["level"] == "warning")

    if n_critical >= 2 or (n_critical >= 1 and n_warning >= 2):
        overall = "reject"
    elif n_critical == 1 or n_warning >= 3:
        overall = "concern"
    elif n_warning >= 1 or len(flags) >= 2:
        overall = "caution"
    else:
        overall = "safe"

    # Drug interaction risk (CYP-specific)
    if cyp_flags >= 2:
        drug_interaction_risk: Literal["low", "moderate", "high"] = "high"
    elif cyp_flags == 1:
        drug_interaction_risk = "moderate"
    else:
        drug_interaction_risk = "low"

    return {
        "overall_safety": overall,
        "flags": flags,
        "n_flags": len(flags),
        "safe_properties": safe_properties,
        "drug_interaction_risk": drug_interaction_risk,
    }


# ---------------------------------------------------------------------------
# 2. Structural alerts (PAINS, Brenk) via RDKit FilterCatalog
# ---------------------------------------------------------------------------

# Severity map — Brenk patterns are generally less severe than PAINS
_SEVERITY_BY_CATALOG = {
    "PAINS": "warning",   # PAINS = pan-assay interference — assay artifact risk
    "BRENK": "flag",      # Brenk = unstable / reactive — lower severity
}

def compute_structural_alerts(smiles: str) -> list[dict]:
    """Identify structural alerts using RDKit PAINS and Brenk filters.

    Args:
        smiles: SMILES string of the molecule.

    Returns:
        List of alert dicts:
            {"pattern": str, "smarts": str | None, "severity": "flag"|"warning"|"reject",
             "catalog": str, "description": str}
        Empty list = no alerts found.
    """
    from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return [{"pattern": "INVALID_SMILES", "smarts": None, "severity": "reject",
                 "catalog": "N/A", "description": "Could not parse SMILES string."}]

    params = FilterCatalogParams()
    params.AddCatalog(FilterCatalogParams.FilterCatalogs.PAINS)
    params.AddCatalog(FilterCatalogParams.FilterCatalogs.BRENK)
    catalog = FilterCatalog(params)

    alerts: list[dict] = []
    matches = catalog.GetMatches(mol)
    for entry in matches:
        try:
            catalog_name = entry.GetProp("Scope")
        except KeyError:
            catalog_name = "UNKNOWN"
        # Scope is e.g. "PAINS filters (family A)" or "BRENK" — detect prefix
        upper = catalog_name.upper()
        if "PAINS" in upper:
            catalog_prefix = "PAINS"
        elif "BRENK" in upper:
            catalog_prefix = "BRENK"
        else:
            catalog_prefix = upper.split()[0]
        severity = _SEVERITY_BY_CATALOG.get(catalog_prefix, "flag")

        # Some entries expose a SMARTS
        try:
            smarts = entry.GetProp("FilterSMARTS")
        except KeyError:
            smarts = None

        alerts.append({
            "pattern": entry.GetDescription(),
            "smarts": smarts,
            "severity": severity,
            "catalog": catalog_name,
            "description": (
                f"{entry.GetDescription()} — potential assay interference or reactive group "
                f"({catalog_prefix} filter)."
            ),
        })

    return alerts


# ---------------------------------------------------------------------------
# 3. Composite selectivity / drug candidate score
# ---------------------------------------------------------------------------

def compute_selectivity_score(
    admet_profile: dict,
    binding_affinity: float,
    smiles: str | None = None,
) -> dict:
    """Compute a composite 0–100 score for a drug candidate.

    Higher score = better drug candidate.

    Components (each 0–100, then weighted):
    - Binding component   (40%): derived from docking affinity (kcal/mol)
    - Safety component    (40%): penalised by safety flags
    - Drug-likeness       (20%): QED + Lipinski from ADMET profile

    Args:
        admet_profile: ADMET-AI predictions dict.
        binding_affinity: Docking score in kcal/mol (negative = better).
                          Typical range: −12 (excellent) to −5 (weak).
        smiles: Optional SMILES for QED calculation.  If None, falls back to
                Lipinski score from admet_profile.

    Returns:
        {
            "composite_score": float,     0–100
            "binding_component": float,   0–100
            "safety_component": float,    0–100
            "druglikeness_component": float, 0–100
            "grade": "A" | "B" | "C" | "D" | "F",
            "summary": str,
        }
    """
    # --- Binding component ---
    # −12 kcal/mol → 100, −5 kcal/mol → 0, linear clamp
    aff = float(binding_affinity)
    binding_raw = (aff - (-5.0)) / ((-12.0) - (-5.0))  # 0 at −5, 1 at −12
    binding_score = max(0.0, min(100.0, binding_raw * 100.0))

    # --- Safety component ---
    safety_info = assess_safety_profile(admet_profile)
    n_critical = sum(1 for f in safety_info["flags"] if f["level"] == "critical")
    n_warning = sum(1 for f in safety_info["flags"] if f["level"] == "warning")
    n_flag = sum(1 for f in safety_info["flags"] if f["level"] == "flag")
    safety_penalty = min(100.0, n_critical * 40.0 + n_warning * 15.0 + n_flag * 5.0)
    safety_score = max(0.0, 100.0 - safety_penalty)

    # --- Drug-likeness component ---
    dl_score = _druglikeness_score(admet_profile, smiles)

    # --- Composite ---
    composite = (
        0.40 * binding_score
        + 0.40 * safety_score
        + 0.20 * dl_score
    )

    # Grade
    if composite >= 75:
        grade = "A"
    elif composite >= 60:
        grade = "B"
    elif composite >= 45:
        grade = "C"
    elif composite >= 30:
        grade = "D"
    else:
        grade = "F"

    summary = (
        f"Score {composite:.1f}/100 (grade {grade}): "
        f"binding {binding_score:.0f}, safety {safety_score:.0f}, "
        f"drug-likeness {dl_score:.0f}. "
        f"Overall safety: {safety_info['overall_safety']}; "
        f"drug interaction risk: {safety_info['drug_interaction_risk']}."
    )

    return {
        "composite_score": round(composite, 2),
        "binding_component": round(binding_score, 2),
        "safety_component": round(safety_score, 2),
        "druglikeness_component": round(dl_score, 2),
        "grade": grade,
        "summary": summary,
    }


def _druglikeness_score(admet_profile: dict, smiles: str | None) -> float:
    """Return 0–100 drug-likeness score from ADMET profile + optional QED."""
    score = 0.0
    n = 0

    # QED from RDKit (if SMILES provided)
    if smiles:
        mol = Chem.MolFromSmiles(smiles)
        if mol:
            qed = QED.qed(mol)
            score += qed * 100.0
            n += 1

    # ADMET-AI QED (backup)
    qed_val = admet_profile.get("QED")
    if qed_val is not None and smiles is None:
        score += float(qed_val) * 100.0
        n += 1

    # Lipinski: 1.0 = passes all rules → contributes full 100
    lipinski = admet_profile.get("Lipinski")
    if lipinski is not None:
        score += float(lipinski) * 100.0
        n += 1

    # Bioavailability Ma (0–1)
    bio = admet_profile.get("Bioavailability_Ma")
    if bio is not None:
        score += float(bio) * 100.0
        n += 1

    # HIA (human intestinal absorption) — good oral bioavailability proxy
    hia = admet_profile.get("HIA_Hou")
    if hia is not None:
        score += float(hia) * 100.0
        n += 1

    if n == 0:
        return 50.0  # neutral default if nothing available

    return score / n


# ---------------------------------------------------------------------------
# 4. Convenience: full off-target summary from a scored molecule record
# ---------------------------------------------------------------------------

def full_off_target_report(
    smiles: str,
    admet_profile: dict,
    binding_affinity: float,
) -> dict:
    """One-stop summary of safety, structural alerts, and composite score.

    Args:
        smiles: SMILES string of the molecule.
        admet_profile: ADMET-AI predictions dict (from ADMETModel.predict()).
        binding_affinity: Docking score in kcal/mol.

    Returns:
        {
            "safety": dict from assess_safety_profile,
            "structural_alerts": list from compute_structural_alerts,
            "scoring": dict from compute_selectivity_score,
            "reject": bool,      — True if molecule should be dropped
            "reject_reasons": list[str],
        }
    """
    safety = assess_safety_profile(admet_profile)
    alerts = compute_structural_alerts(smiles)
    scoring = compute_selectivity_score(admet_profile, binding_affinity, smiles=smiles)

    reject_reasons: list[str] = []
    if safety["overall_safety"] == "reject":
        reject_reasons.append(f"Safety profile: {safety['overall_safety']}")
    if any(a["severity"] == "reject" for a in alerts):
        reject_reasons.append("Invalid SMILES or severe structural alert")
    if scoring["composite_score"] < 20.0:
        reject_reasons.append(f"Composite score too low ({scoring['composite_score']:.1f}/100)")

    return {
        "safety": safety,
        "structural_alerts": alerts,
        "scoring": scoring,
        "reject": len(reject_reasons) > 0,
        "reject_reasons": reject_reasons,
    }
