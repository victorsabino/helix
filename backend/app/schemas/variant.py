from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class VariantResponse(BaseModel):
    id: UUID
    job_id: UUID
    gene: str
    variant: str
    uniprot_id: Optional[str] = None
    pathogenicity_score: Optional[float] = None
    clinical_significance: Optional[str] = None
    population_frequency: Optional[float] = None
    details: Optional[dict] = None

    class Config:
        from_attributes = True
