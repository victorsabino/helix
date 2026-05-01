import uuid
from typing import Optional

from sqlalchemy import ForeignKey, String, Float, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class VariantAnalysis(Base):
    __tablename__ = "variant_analyses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    gene: Mapped[str] = mapped_column(String)
    variant: Mapped[str] = mapped_column(String)
    uniprot_id: Mapped[Optional[str]] = mapped_column(String, default=None)
    pathogenicity_score: Mapped[Optional[float]] = mapped_column(Float, default=None)
    clinical_significance: Mapped[Optional[str]] = mapped_column(String, default=None)
    population_frequency: Mapped[Optional[float]] = mapped_column(Float, default=None)
    details: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
