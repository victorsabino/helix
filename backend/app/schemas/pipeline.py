from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class PipelineStartRequest(BaseModel):
    gene: str
    variant: str


class PipelineStartResponse(BaseModel):
    job_id: UUID


class PipelineStatusResponse(BaseModel):
    job_id: UUID
    status: str
    current_layer: int
    current_step: str
    gene: str
    variant: str
    error: Optional[str] = None
    created_at: datetime


class SSEEvent(BaseModel):
    layer: int
    step: str
    message: str
    data: Optional[dict] = None
