class ADMETLabService:
    """Client for ADMETlab 2.0 / 3.0 API. Returns ADMET property predictions for molecules."""

    async def predict(self, smiles: str) -> dict:
        raise NotImplementedError("ADMETlab integration not yet implemented")

    async def batch_predict(self, smiles_list: list[str]) -> list[dict]:
        raise NotImplementedError("ADMETlab integration not yet implemented")
