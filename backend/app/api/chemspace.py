"""Chemical space visualization — t-SNE projection of molecular fingerprints."""
import hashlib
import logging
from functools import lru_cache

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator
from sklearn.manifold import TSNE

logger = logging.getLogger(__name__)
router = APIRouter()

_fp_gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=1024)


@lru_cache(maxsize=32)
def _cached_tsne(smiles_hash: str, smiles_tuple: tuple[str, ...], perplexity: int) -> list[dict]:
    """Cache t-SNE results keyed by hash of SMILES list + perplexity."""
    fps = []
    valid_indices = []
    for i, smi in enumerate(smiles_tuple):
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            continue
        fp = _fp_gen.GetFingerprintAsNumPy(mol)
        fps.append(fp.astype(np.float32))
        valid_indices.append(i)

    if len(fps) < 3:
        return []

    X = np.array(fps)
    perp = min(perplexity, len(fps) - 1)
    tsne = TSNE(n_components=2, perplexity=max(2, perp), random_state=42, max_iter=1000)
    coords = tsne.fit_transform(X)

    for dim in range(2):
        mn, mx = float(coords[:, dim].min()), float(coords[:, dim].max())
        if mx > mn:
            coords[:, dim] = (coords[:, dim] - mn) / (mx - mn) * 100
        else:
            coords[:, dim] = 50.0

    return [
        {"x": round(float(coords[j, 0]), 2), "y": round(float(coords[j, 1]), 2),
         "smiles": smiles_tuple[idx], "index": idx}
        for j, idx in enumerate(valid_indices)
    ]


class ChemSpaceRequest(BaseModel):
    smiles_list: list[str]
    perplexity: int = 10


class Point2D(BaseModel):
    x: float
    y: float
    smiles: str
    index: int


class ChemSpaceResponse(BaseModel):
    points: list[Point2D]


@router.post("/project", response_model=ChemSpaceResponse)
def project_chemical_space(request: ChemSpaceRequest):
    """Project molecules into 2D chemical space using Morgan fingerprints + t-SNE.

    Sync def — FastAPI runs this in a threadpool so it won't block the event loop.
    """
    if len(request.smiles_list) < 3:
        raise HTTPException(status_code=400, detail="Need at least 3 molecules for projection")

    try:
        smiles_tuple = tuple(request.smiles_list)
        cache_key = hashlib.md5(str(smiles_tuple).encode() + str(request.perplexity).encode()).hexdigest()

        results = _cached_tsne(cache_key, smiles_tuple, request.perplexity)

        if not results:
            raise HTTPException(status_code=400, detail="Too few valid molecules for projection")

        return ChemSpaceResponse(points=[Point2D(**r) for r in results])

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Chemical space projection failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e)[:200])
