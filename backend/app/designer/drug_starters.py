"""Drug starter lookup for the designer's 'Start from known drug' flow.

Given a goal (condition, targets, effects, avoid, prefer), returns 3-5 FDA
drugs that are good starting points. Ranking is a simple weighted score over
text matches, target class, tags, and (as a tiebreak) QED.
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from typing import Any

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data",
    "drugs",
    "fda_starters.db",
)


@dataclass
class Starter:
    id: int
    name: str
    smiles: str
    indication: str
    target_class: str
    targets: list[str]
    mw: float
    logp: float
    hbd: int
    hba: int
    qed: float
    oral: bool
    tags: list[str]
    notes: str
    score: float = 0.0
    reasons: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "smiles": self.smiles,
            "indication": self.indication,
            "target_class": self.target_class,
            "targets": self.targets,
            "properties": {
                "mw": self.mw,
                "logp": self.logp,
                "hbd": self.hbd,
                "hba": self.hba,
                "qed": self.qed,
            },
            "oral": self.oral,
            "tags": self.tags,
            "notes": self.notes,
            "score": round(self.score, 3),
            "reasons": self.reasons or [],
        }


def _row_to_starter(row: sqlite3.Row) -> Starter:
    return Starter(
        id=row["id"],
        name=row["name"],
        smiles=row["smiles"],
        indication=row["indication"] or "",
        target_class=row["target_class"] or "",
        targets=[t for t in (row["targets"] or "").split(",") if t],
        mw=row["mw"] or 0.0,
        logp=row["logp"] or 0.0,
        hbd=row["hbd"] or 0,
        hba=row["hba"] or 0,
        qed=row["qed"] or 0.0,
        oral=bool(row["oral"]),
        tags=[t for t in (row["tags"] or "").split(",") if t],
        notes=row["notes"] or "",
    )


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def _all_starters() -> list[Starter]:
    if not os.path.exists(DB_PATH):
        return []
    con = _connect()
    try:
        rows = con.execute("SELECT * FROM starters").fetchall()
        return [_row_to_starter(r) for r in rows]
    finally:
        con.close()


# Map common condition keywords to tag-based boosts. Keeps the ranker simple:
# if the goal mentions a condition in the LHS, drugs with any matching RHS tag
# get a score bonus.
CONDITION_TO_TAGS: dict[str, list[str]] = {
    "cancer": ["oncology"],
    "tumor": ["oncology"],
    "leukemia": ["oncology"],
    "lymphoma": ["oncology"],
    "melanoma": ["oncology"],
    "lung cancer": ["oncology"],
    "breast cancer": ["oncology"],
    "diabetes": ["antidiabetic"],
    "hypertension": ["cardiovascular"],
    "blood pressure": ["cardiovascular"],
    "heart failure": ["cardiovascular"],
    "cholesterol": ["statin", "cardiovascular"],
    "depression": ["psychiatry", "ssri"],
    "anxiety": ["psychiatry", "benzodiazepine"],
    "alzheimer": ["alzheimer", "cns_penetrant"],
    "epilepsy": ["neuropathic", "cns_penetrant"],
    "seizure": ["neuropathic", "cns_penetrant"],
    "pain": ["analgesic", "nsaid"],
    "inflammation": ["nsaid"],
    "asthma": ["respiratory"],
    "copd": ["respiratory"],
    "infection": ["antibiotic"],
    "bacterial": ["antibiotic"],
    "viral": ["antiviral"],
    "fungal": ["antifungal"],
    "gerd": ["ppi", "gi"],
    "ulcer": ["ppi", "gi"],
    "thyroid": ["hormone"],
    "thrombosis": ["anticoagulant"],
    "afib": ["anticoagulant"],
    "atrial fibrillation": ["anticoagulant"],
    "allergy": ["antihistamine"],
}


def rank_starters(
    *,
    condition: str | None = None,
    targets: list[str] | None = None,
    effects: list[str] | None = None,
    avoid: list[str] | None = None,
    prefer: list[str] | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return the top `limit` drug starters ranked against the goal.

    Scoring (weights chosen to keep behavior predictable):
      +3.0  direct target match (goal.targets ∩ drug.targets)
      +2.0  condition keyword → tag match
      +1.5  prefer tag/keyword match
      +1.0  indication substring match
      -3.0  avoid tag/keyword match (can push below zero → excluded)
      +0.5  'oral' when goal doesn't specify otherwise (soft default)
      +QED  (0..1) tiebreak

    If everything is None/empty, returns the top `limit` by QED — acts as a
    'surprise me' default.
    """
    targets = targets or []
    effects = effects or []
    avoid = avoid or []
    prefer = prefer or []

    target_set = {t.strip().upper() for t in targets if t.strip()}
    effects_lower = [e.lower() for e in effects]
    avoid_lower = [a.lower() for a in avoid]
    prefer_lower = [p.lower() for p in prefer]
    condition_lower = (condition or "").strip().lower()

    # Derive tag boosts from the condition keyword.
    condition_tag_boosts: list[str] = []
    for key, tags in CONDITION_TO_TAGS.items():
        if key in condition_lower:
            condition_tag_boosts.extend(tags)

    results: list[Starter] = []
    for s in _all_starters():
        drug_tags_lower = [t.lower() for t in s.tags]
        drug_targets_upper = {t.upper() for t in s.targets}
        drug_indication_lower = s.indication.lower()

        # Hard-filter avoid: if any avoid keyword matches any tag, drop the
        # drug entirely — positive signals must never drown out the user's
        # explicit "don't show me this" preference.
        if any(a and any(a in tag for tag in drug_tags_lower) for a in avoid_lower):
            continue

        score = 0.0
        reasons: list[str] = []

        # Target match
        common_targets = target_set & drug_targets_upper
        if common_targets:
            score += 3.0 * len(common_targets)
            reasons.append(f"targets {', '.join(sorted(common_targets))}")

        # Condition → tag boost
        if any(tag in drug_tags_lower for tag in condition_tag_boosts):
            score += 2.0
            reasons.append(f"class fit for '{condition}'")

        # Condition keyword matches indication text
        if condition_lower and condition_lower in drug_indication_lower:
            score += 1.0
            reasons.append(f"indicated for '{condition}'")

        # Prefer/effect match → +1.5 per hit
        for p in prefer_lower + effects_lower:
            if any(p in tag for tag in drug_tags_lower) or p in drug_indication_lower:
                score += 1.5
                reasons.append(f"matches prefer '{p}'")
                break  # one per drug to avoid runaway

        # Oral soft default
        if s.oral:
            score += 0.5

        # Tiebreak on QED
        score += s.qed

        s.score = score
        s.reasons = reasons
        results.append(s)

    # No more soft penalty; avoid is a hard skip above. Keep a light threshold
    # so the "surprise me" fallback still returns something reasonable.
    results.sort(key=lambda r: r.score, reverse=True)
    return [r.to_dict() for r in results[: max(1, min(limit, 20))]]
