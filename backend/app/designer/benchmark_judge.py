"""Generic benchmark judge — works for any (target, reference_drug) pair.

Replaces the one-off /tmp/sotorasib_judge.py. Anything that wants to score a
candidate against a known reference imports `judge(candidate, reference,
required_features=...)` and gets back a 5-axis fitness report.

Two key changes from the sotorasib script:

1. **Lipinski axis is a relative match, not an absolute pass.** Many real
   oncology drugs (sotorasib MW 577, ibrutinib MW 440, palbociclib MW 447)
   either fail Lipinski or sit right at the edge. Penalizing the candidate
   for matching the target's drug-likeness profile is a methodology bug.
   The new axis passes when the candidate's Lipinski-violation count is
   ≤ the reference's count + 1 — i.e. "as drug-like as the reference, give
   or take one violation."

2. **`required_features` is target-specific** but generic in shape. The
   sotorasib benchmark requires an acrylamide warhead; an osimertinib
   benchmark would too; an imatinib benchmark requires a phenylaminopyrimidine.
   Each benchmark entry declares its own SMARTS list, so the judge stays
   target-agnostic.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

try:
    from rdkit import Chem, RDLogger
    from rdkit.Chem import AllChem, DataStructs, Descriptors, QED, Crippen, Lipinski
    RDLogger.DisableLog("rdApp.warning")
    _HAS_RDKIT = True
except Exception:  # pragma: no cover
    _HAS_RDKIT = False


@dataclass
class JudgeResult:
    valid: bool = False
    smiles: str = ""
    tanimoto_to_reference: float = 0.0
    has_required_features: bool = False
    feature_match_count: int = 0
    feature_total: int = 0
    mw: float = 0.0
    logp: float = 0.0
    qed: float = 0.0
    hbd: int = 0
    hba: int = 0
    lipinski_violations: int = 0
    lipinski_relative_pass: bool = False
    reviewers: dict[str, int] = field(default_factory=dict)
    reviewers_ok: bool = False
    axes: dict[str, bool] = field(default_factory=dict)
    axes_passed: int = 0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "smiles": self.smiles,
            "tanimoto_to_reference": round(self.tanimoto_to_reference, 3),
            "has_required_features": self.has_required_features,
            "feature_match_count": self.feature_match_count,
            "feature_total": self.feature_total,
            "mw": self.mw,
            "logp": self.logp,
            "qed": self.qed,
            "lipinski_violations": self.lipinski_violations,
            "lipinski_relative_pass": self.lipinski_relative_pass,
            "reviewers": self.reviewers,
            "reviewers_ok": self.reviewers_ok,
            "axes": self.axes,
            "axes_passed": self.axes_passed,
            "error": self.error,
        }


def _count_lipinski_violations(mol) -> int:
    v = 0
    if Descriptors.MolWt(mol) > 500:
        v += 1
    if Crippen.MolLogP(mol) > 5:
        v += 1
    if Lipinski.NumHDonors(mol) > 5:
        v += 1
    if Lipinski.NumHAcceptors(mol) > 10:
        v += 1
    return v


def _compute_morgan(mol, radius=2, n_bits=2048):
    return AllChem.GetMorganFingerprintAsBitVect(mol, radius, n_bits)


def _post_review(smiles: str, base_url: str = "http://localhost:8001") -> dict:
    """Call the running backend's /review endpoint. Returns empty dict on
    network error so the judge degrades gracefully when the backend is down.
    """
    import urllib.error
    import urllib.request
    body = json.dumps({"smiles": smiles}).encode()
    req = urllib.request.Request(
        f"{base_url}/api/designer/review",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return {"reports": []}


def judge(
    candidate_smiles: str,
    reference_smiles: str,
    required_feature_smarts: list[str] | None = None,
    tanimoto_strong_threshold: float = 0.50,
    tanimoto_decent_threshold: float = 0.30,
    base_url: str = "http://localhost:8001",
) -> JudgeResult:
    """Score a candidate molecule against a known reference drug.

    Returns a JudgeResult with:
      - tanimoto_to_reference: Morgan-FP Tanimoto, 0..1
      - has_required_features: True iff EVERY SMARTS in `required_feature_smarts`
        is present in the candidate
      - lipinski_relative_pass: True iff candidate's violation count is
        ≤ reference's + 1 (matches the reference's drug-likeness profile)
      - reviewers_ok: True iff all 4 reviewer subagents return ≥ 60
      - axes_passed: count of the 5 axes that passed
    """
    result = JudgeResult(smiles=candidate_smiles)
    if not _HAS_RDKIT:
        result.error = "RDKit unavailable"
        return result

    cand_mol = Chem.MolFromSmiles(candidate_smiles)
    ref_mol = Chem.MolFromSmiles(reference_smiles)
    if cand_mol is None or ref_mol is None:
        result.error = "Could not parse SMILES"
        return result

    result.valid = True

    # Tanimoto vs reference (Morgan radius=2, 2048 bits — same as run 1).
    cand_fp = _compute_morgan(cand_mol)
    ref_fp = _compute_morgan(ref_mol)
    result.tanimoto_to_reference = DataStructs.TanimotoSimilarity(cand_fp, ref_fp)

    # Required-feature check (target-specific, generic in shape).
    feature_smarts = required_feature_smarts or []
    matches = 0
    for sm in feature_smarts:
        patt = Chem.MolFromSmarts(sm)
        if patt is not None and cand_mol.HasSubstructMatch(patt):
            matches += 1
    result.feature_match_count = matches
    result.feature_total = len(feature_smarts)
    result.has_required_features = (
        matches == len(feature_smarts) and len(feature_smarts) > 0
    )

    # Properties
    result.mw = round(Descriptors.MolWt(cand_mol), 1)
    result.logp = round(Crippen.MolLogP(cand_mol), 2)
    result.qed = round(QED.qed(cand_mol), 3)
    result.hbd = int(Lipinski.NumHDonors(cand_mol))
    result.hba = int(Lipinski.NumHAcceptors(cand_mol))

    # Relative Lipinski — does the candidate match the reference's profile?
    cand_violations = _count_lipinski_violations(cand_mol)
    ref_violations = _count_lipinski_violations(ref_mol)
    result.lipinski_violations = cand_violations
    result.lipinski_relative_pass = cand_violations <= ref_violations + 1

    # Reviewers (calls the running backend; degrades gracefully on failure)
    review = _post_review(candidate_smiles, base_url=base_url)
    result.reviewers = {
        r["reviewer"]: r["score"] for r in review.get("reports", [])
    }
    result.reviewers_ok = (
        len(result.reviewers) == 4
        and all(s >= 60 for s in result.reviewers.values())
    )

    # 5 axes
    result.axes = {
        f"tanimoto>={tanimoto_decent_threshold}": (
            result.tanimoto_to_reference >= tanimoto_decent_threshold
        ),
        "required_features": result.has_required_features,
        "lipinski_relative": result.lipinski_relative_pass,
        "reviewers>=60": result.reviewers_ok,
        f"tanimoto>={tanimoto_strong_threshold}": (
            result.tanimoto_to_reference >= tanimoto_strong_threshold
        ),
    }
    result.axes_passed = sum(1 for v in result.axes.values() if v)
    return result


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("usage: benchmark_judge.py <candidate_smiles> <reference_smiles> [feature_smarts...]")
        sys.exit(1)
    cand, ref = sys.argv[1], sys.argv[2]
    feats = sys.argv[3:] if len(sys.argv) > 3 else []
    r = judge(cand, ref, required_feature_smarts=feats)
    print(json.dumps(r.to_dict(), indent=2))
