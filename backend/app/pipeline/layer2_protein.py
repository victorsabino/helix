import os

import httpx


async def fetch_protein(uniprot_id: str, use_mocks: bool = True) -> dict:
    data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data", "structures")
    os.makedirs(data_dir, exist_ok=True)
    pdb_path = os.path.abspath(os.path.join(data_dir, f"{uniprot_id}.pdb"))

    if os.path.exists(pdb_path):
        return {"uniprot_id": uniprot_id, "source": "alphafold_cached", "pdb_path": pdb_path}

    if use_mocks:
        return mock_protein(uniprot_id, pdb_path)

    # Real: fetch from AlphaFold DB, fall back to mock if not found
    try:
        return await _fetch_alphafold(uniprot_id, pdb_path)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            # Structure not available in AlphaFold — use mock
            return mock_protein(uniprot_id, pdb_path)
        raise


async def _fetch_alphafold(uniprot_id: str, pdb_path: str) -> dict:
    """Fetch protein structure from AlphaFold DB."""
    async with httpx.AsyncClient(timeout=60) as client:
        # Get prediction metadata
        resp = await client.get(
            f"https://alphafold.ebi.ac.uk/api/prediction/{uniprot_id}"
        )
        resp.raise_for_status()
        prediction = resp.json()[0]
        pdb_url = prediction["pdbUrl"]
        confidence = prediction.get("globalMetricValue")

        # Download PDB file
        pdb_resp = await client.get(pdb_url)
        pdb_resp.raise_for_status()
        with open(pdb_path, "w") as f:
            f.write(pdb_resp.text)

    return {
        "uniprot_id": uniprot_id,
        "source": "alphafold",
        "pdb_path": pdb_path,
        "confidence": confidence,
        "model_id": prediction.get("modelEntityId"),
    }


def mock_protein(uniprot_id: str, pdb_path: str) -> dict:
    mock_pdb = """HEADER    COLLAGEN
TITLE     MOCK STRUCTURE FOR COL5A1
ATOM      1  N   GLY A   1       0.000   0.000   0.000  1.00  0.00           N
ATOM      2  CA  GLY A   1       1.458   0.000   0.000  1.00  0.00           C
ATOM      3  C   GLY A   1       2.009   1.420   0.000  1.00  0.00           C
ATOM      4  O   GLY A   1       1.246   2.390   0.000  1.00  0.00           O
END
"""
    with open(pdb_path, "w") as f:
        f.write(mock_pdb)
    return {"uniprot_id": uniprot_id, "source": "mock", "pdb_path": pdb_path}
