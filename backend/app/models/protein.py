import uuid
from typing import Optional

from sqlalchemy import ForeignKey, String, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Protein(Base):
    __tablename__ = "proteins"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"))
    uniprot_id: Mapped[str] = mapped_column(String)
    gene: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)  # "alphafold" or "pdb"
    pdb_path: Mapped[str] = mapped_column(String)  # local file path
    binding_pockets: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
