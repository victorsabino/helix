import uuid
from typing import Optional

from sqlalchemy import ForeignKey, String, Float, Integer, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Molecule(Base):
    __tablename__ = "molecules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    smiles: Mapped[str] = mapped_column(String)
    mol_weight: Mapped[Optional[float]] = mapped_column(Float, default=None)
    logp: Mapped[Optional[float]] = mapped_column(Float, default=None)
    hbd: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    hba: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    qed_score: Mapped[Optional[float]] = mapped_column(Float, default=None)
    sa_score: Mapped[Optional[float]] = mapped_column(Float, default=None)
    lipinski_pass: Mapped[Optional[bool]] = mapped_column(Boolean, default=None)
    binding_affinity: Mapped[Optional[float]] = mapped_column(Float, default=None)
    admet_profile: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
    sdf_path: Mapped[Optional[str]] = mapped_column(String, default=None)
    rank: Mapped[Optional[int]] = mapped_column(Integer, default=None)
