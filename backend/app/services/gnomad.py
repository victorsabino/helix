class GnomADService:
    """Client for the gnomAD GraphQL API. Returns population allele frequencies."""

    async def get_allele_frequency(self, gene: str, variant: str) -> float:
        raise NotImplementedError("gnomAD integration not yet implemented")

    async def get_variant_details(self, variant_id: str) -> dict:
        raise NotImplementedError("gnomAD integration not yet implemented")
