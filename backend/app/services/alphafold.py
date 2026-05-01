class AlphaFoldService:
    """Client for the AlphaFold EBI API. Downloads predicted protein structures."""

    async def get_structure_url(self, uniprot_id: str) -> str:
        raise NotImplementedError("AlphaFold integration not yet implemented")

    async def download_pdb(self, uniprot_id: str, dest_path: str) -> str:
        raise NotImplementedError("AlphaFold integration not yet implemented")
