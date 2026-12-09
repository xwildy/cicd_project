"""Схемы Pydantic: формат входных и выходных данных API."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

STATUSES = ("new", "running", "success", "failed")


class RepositoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    vcs_url: str = Field(..., min_length=5)


class RepositoryOut(RepositoryCreate):
    id: int
    model_config = {"from_attributes": True}


class PipelineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    repository_id: int


class PipelineOut(PipelineCreate):
    id: int
    model_config = {"from_attributes": True}


class RunCreate(BaseModel):
    pipeline_id: int
    commit_sha: Optional[str] = Field(None, max_length=40)


class RunStatusUpdate(BaseModel):
    status: Literal["new", "running", "success", "failed"]


class RunOut(BaseModel):
    id: int
    pipeline_id: int
    status: str
    commit_sha: Optional[str]
    created_at: Optional[datetime]
    model_config = {"from_attributes": True}


# ---------- ЛР5: цифровой двойник ----------
class PredictRequest(BaseModel):
    stages: int = Field(..., ge=1, le=20)
    jobs: int = Field(..., ge=1, le=100)
    kloc: float = Field(..., ge=0)
    cache_hit: float = Field(..., ge=0, le=1)
    tests: int = Field(..., ge=0)
    runner: Literal[0, 1] = 0  # 0=docker, 1=k8s


class PredictResponse(BaseModel):
    predicted_seconds: float
