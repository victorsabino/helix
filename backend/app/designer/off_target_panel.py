"""Off-target safety panel for the selectivity acceptance axis.

Phase 7 — replaces the placeholder selectivity axis with real Vina docks
against a universal anti-target panel. A candidate that docks strongly on
the on-target but weakly on the panel gets a high selectivity index (SI).

The panel is intentionally SMALL (3 universal anti-targets) because:
  1. Dock cost: ~10-30s per target, and dossier generation is interactive
  2. Generality: hERG / CYP3A4 / CYP2D6 are relevant for every oral drug,
     regardless of therapy area
  3. Cache hit rate: a small fixed panel means docks cache across all
     candidate evaluations, amortizing the cost

Expanding the panel to per-class anti-targets (paralogs, kinome bleed for
kinases, etc.) is a follow-up once the minimum viable version is proven.

Public API:
  PANEL: list[dict]                         -- the static panel definition
  async dock_panel(smiles, target_gene)     -- dock candidate on all panel
                                               members + the on-target
"""
from __future__ import annotations

import logging
import math
from typing import Any

logger = logging.getLogger(__name__)


# Universal anti-target panel. UniProt accessions so the structure_fetcher
# can pull them from AlphaFold on first use. Each entry has:
#   - uniprot: accession (structure_fetcher input)
#   - gene:    HGNC symbol (for human-readable labels)
#   - role:    what bad thing happens if the candidate binds here
PANEL: list[dict[str, str]] = [
    {
        "uniprot": "Q12809",
        "gene": "KCNH2",
        "role": "hERG — cardiac arrhythmia risk (QT prolongation)",
    },
    {
        "uniprot": "P08684",
        "gene": "CYP3A4",
        "role": "CYP3A4 — major oxidative metabolism; binding predicts DDI",
    },
    {
        "uniprot": "P10635",
        "gene": "CYP2D6",
        "role": "CYP2D6 — polymorphic metabolism; affects dosing",
    },
]

# In-memory dock cache: key = (canonical_smiles, uniprot), value = ΔG kcal/mol.
# Docks are deterministic (same grid + same molecule → same score) so caching
# across dossier calls is safe and critical for latency.
_DOCK_CACHE: dict[tuple[str, str], float] = {}


def _canon(smiles: str) -> str:
    try:
        from rdkit import Chem
        m = Chem.MolFromSmiles(smiles)
        return Chem.MolToSmiles(m) if m is not None else smiles
    except Exception:
        return smiles


async def _dock_one(smiles: str, uniprot_or_gene: str) -> float | None:
    """Dock a single candidate against a single target. Returns ΔG in
    kcal/mol, or None if structure unavailable / dock failed. Cached."""
    canon = _canon(smiles)
    key = (canon, uniprot_or_gene)
    if key in _DOCK_CACHE:
        return _DOCK_CACHE[key]
    try:
        from app.api.mol_designer import _dock_molecule
        result = await _dock_molecule(smiles, uniprot_or_gene)
        if result is not None:
            _DOCK_CACHE[key] = result
        return result
    except Exception as e:
        logger.debug("dock %s failed: %s", uniprot_or_gene, e)
        return None


async def dock_panel(smiles: str, target_gene: str | None) -> dict[str, Any]:
    """Dock a candidate on the on-target + all panel anti-targets in parallel.

    Returns a dict:
      {
        "on_target": {"gene": str, "dg": float | None},
        "off_targets": [
            {"gene": str, "uniprot": str, "role": str, "dg": float | None},
            ...
        ],
      }

    Any entry with dg=None means that structure couldn't be docked (no
    cached PDB, AlphaFold miss, dock timeout). The acceptance gate treats
    None off-targets as "unknown" and drops them from the SI computation.
    """
    import asyncio

    on_dg: float | None = None
    if target_gene:
        on_dg = await _dock_one(smiles, target_gene)

    # Dock all panel members in parallel — they share no state.
    panel_tasks = [_dock_one(smiles, p["uniprot"]) for p in PANEL]
    panel_dgs = await asyncio.gather(*panel_tasks, return_exceptions=False)

    off_targets = []
    for p, dg in zip(PANEL, panel_dgs):
        off_targets.append({
            "gene": p["gene"],
            "uniprot": p["uniprot"],
            "role": p["role"],
            "dg": dg,
        })

    return {
        "on_target": {"gene": target_gene or "(none)", "dg": on_dg},
        "off_targets": off_targets,
    }


def compute_selectivity_index(
    on_dg: float | None,
    off_dgs: list[float | None],
) -> tuple[float | None, str]:
    """Compute a selectivity index from Vina ΔG values.

    SI definition: Ki(tightest off-target) / Ki(on-target). Via the
    Boltzmann relation Ki = exp(ΔG/RT), this simplifies to:
      SI = exp((ΔG_off_best - ΔG_on) / RT)
    where ΔG_off_best is the MOST negative (tightest) off-target. More
    negative ΔG_on than ΔG_off → SI > 1 (selective). RT at 298K ≈ 0.593 kcal/mol.

    Returns (SI value, human-readable detail). SI may be None if we can't
    compute it (missing on-target dock or all off-target docks None).
    """
    if on_dg is None:
        return None, "on-target dock unavailable — cannot compute SI"
    valid_offs = [dg for dg in off_dgs if dg is not None]
    if not valid_offs:
        return None, "all off-target docks unavailable — cannot compute SI"
    tightest_off = min(valid_offs)  # most negative = strongest bind
    rt = 0.593  # kcal/mol at 298K
    try:
        si = math.exp((tightest_off - on_dg) / rt)
    except (ValueError, OverflowError):
        return None, "SI math overflow"
    return si, (
        f"on={on_dg:.2f} tightest_off={tightest_off:.2f} kcal/mol "
        f"(panel n={len(valid_offs)}/{len(off_dgs)})"
    )


def clear_cache() -> None:
    """Clear the in-memory dock cache. Useful for tests."""
    _DOCK_CACHE.clear()
