from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class MoleculeResponse(BaseModel):
    id: UUID
    job_id: UUID
    smiles: str
    mol_weight: Optional[float] = None
    logp: Optional[float] = None
    hbd: Optional[int] = None
    hba: Optional[int] = None
    qed_score: Optional[float] = None
    sa_score: Optional[float] = None
    lipinski_pass: Optional[bool] = None
    binding_affinity: Optional[float] = None
    admet_profile: Optional[dict] = None
    sdf_path: Optional[str] = None
    rank: Optional[int] = None

    class Config:
        from_attributes = True


class MoleculeListResponse(BaseModel):
    molecules: list[MoleculeResponse]
    total: int
