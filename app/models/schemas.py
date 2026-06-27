from enum import Enum
from typing import Optional

from pydantic import BaseModel


class JobStatus(str, Enum):
    PENDING = "pending"
    TRANSCRIBING = "transcribing"
    COMPLETED = "completed"
    FAILED = "failed"


class TranscribeResponse(BaseModel):
    job_id: str
    status: JobStatus


class SegmentSchema(BaseModel):
    start: float
    end: float
    text: str


class JobResultResponse(BaseModel):
    job_id: str
    status: JobStatus
    progress: float
    language: Optional[str] = None
    text: Optional[str] = None
    segments: Optional[list[SegmentSchema]] = None
    error: Optional[str] = None


class ProgressMessage(BaseModel):
    job_id: str
    status: JobStatus
    progress: float
    message: Optional[str] = None
    language: Optional[str] = None
