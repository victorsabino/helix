"""Directed medicinal-chemistry transforms.

Each transform takes a SMILES + optional anchor args and returns a list of
new SMILES (a transform may legally produce multiple regiochemistry-distinct
products). All transforms are RDKit-based; the LLM never edits SMILES
directly. Its only job is to *classify* a natural-language instruction into
the right transform name from a curated registry.

Public API:
  REGISTRY: dict[str, TransformDef]    -- name -> (description, fn, category)
  list_transforms(category?) -> list[TransformDef]
  apply(name, smiles, **kwargs) -> TransformResult
  catalog_for_llm() -> str             -- formatted list for prompt injection
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

try:
    from rdkit import Chem
    from rdkit.Chem import AllChem, RWMol
    _HAS_RDKIT = True
except Exception:  # pragma: no cover
    _HAS_RDKIT = False


@dataclass
class TransformResult:
    name: str
    success: bool
    products: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "success": self.success,
            "products": self.products,
            "error": self.error,
        }


TransformFn = Callable[[str], list[str]]


@dataclass
class TransformDef:
    name: str
    description: str
    category: str
    fn: TransformFn


REGISTRY: dict[str, TransformDef] = {}


def register(name: str, description: str, category: str):
    def deco(fn: TransformFn) -> TransformFn:
        REGISTRY[name] = TransformDef(name, description, category, fn)
        return fn
    return deco


def list_transforms(category: Optional[str] = None) -> list[TransformDef]:
    items = list(REGISTRY.values())
    if category:
        items = [t for t in items if t.category == category]
    return sorted(items, key=lambda t: (t.category, t.name))


def catalog_for_llm() -> str:
    """Format the registry as a prompt-ready listing keyed by category."""
    if not REGISTRY:
        return "(no transforms registered)"
    by_cat: dict[str, list[TransformDef]] = {}
    for t in REGISTRY.values():
        by_cat.setdefault(t.category, []).append(t)
    out: list[str] = []
    for cat in sorted(by_cat):
        out.append(f"\n[{cat}]")
        for t in sorted(by_cat[cat], key=lambda x: x.name):
            out.append(f"- {t.name}: {t.description}")
    return "\n".join(out).strip()


def apply(name: str, smiles: str, **kwargs) -> TransformResult:
    if name not in REGISTRY:
        return TransformResult(
            name=name, success=False, error=f"Unknown transform: {name}"
        )
    t = REGISTRY[name]
    if not _HAS_RDKIT:
        return TransformResult(name=name, success=False, error="RDKit unavailable")
    if not smiles:
        return TransformResult(name=name, success=False, error="No SMILES provided")
    if Chem.MolFromSmiles(smiles) is None:
        return TransformResult(name=name, success=False, error="Could not parse SMILES")
    try:
        products = t.fn(smiles)
        # De-duplicate, validate every product, canonicalize.
        seen: set[str] = set()
        valid: list[str] = []
        for p in products:
            mol = Chem.MolFromSmiles(p) if p else None
            if mol is None:
                continue
            canon = Chem.MolToSmiles(mol)
            if canon not in seen and canon != Chem.CanonSmiles(smiles):
                seen.add(canon)
                valid.append(canon)
        if not valid:
            return TransformResult(
                name=name,
                success=False,
                error="Transform produced no valid distinct products",
            )
        return TransformResult(name=name, success=True, products=valid)
    except Exception as e:
        return TransformResult(name=name, success=False, error=str(e)[:200])


# ─── Helper: run an RDKit reaction SMARTS and collect products ──────────────

def _run_reaction(reaction_smarts: str, smiles: str) -> list[str]:
    """Apply a reaction SMARTS and return all unique product SMILES."""
    rxn = AllChem.ReactionFromSmarts(reaction_smarts)
    if rxn is None:
        return []
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return []
    products: list[str] = []
    seen: set[str] = set()
    try:
        outcomes = rxn.RunReactants((mol,))
    except Exception:
        return []
    for outcome in outcomes:
        for p in outcome:
            try:
                Chem.SanitizeMol(p)
                smi = Chem.MolToSmiles(p)
                if smi and smi not in seen:
                    seen.add(smi)
                    products.append(smi)
            except Exception:
                continue
    return products


# Import the transform modules so their @register decorators run.
from . import warheads  # noqa: F401,E402
from . import bioisosteres  # noqa: F401,E402
from . import property_tuning  # noqa: F401,E402
from . import ring_edits  # noqa: F401,E402
from . import amine_creators  # noqa: F401,E402
from . import scaffold_edits  # noqa: F401,E402
from . import transporter_motifs  # noqa: F401,E402
from . import antiviral_motifs  # noqa: F401,E402
from . import nuclear_receptor_motifs  # noqa: F401,E402
from . import enzyme_inhibitor_motifs  # noqa: F401,E402
from . import kinase_warheads  # noqa: F401,E402
from . import collagen_stabilizers  # noqa: F401,E402
