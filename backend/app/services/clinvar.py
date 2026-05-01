class ClinVarService:
    """Client for the ClinVar API. Returns variant pathogenicity and clinical significance."""

    async def get_variant(self, gene: str, variant: str) -> dict:
        raise NotImplementedError("ClinVar integration not yet implemented")

    async def get_pathogenicity(self, variant_id: str) -> float:
        raise NotImplementedError("ClinVar integration not yet implemented")
