from typing import Protocol, Any


class MoleculeGenerator(Protocol):
    async def generate(self, protein_data: dict, variant_data: dict, n: int = 15) -> list[dict]:
        ...


class MoleculeScorer(Protocol):
    async def score(self, smiles: str, protein_data: dict) -> dict:
        ...
