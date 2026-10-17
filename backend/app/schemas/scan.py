from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class ScanStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ScanStatusUpdate(BaseModel):
    status: ScanStatus


class ScanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    status: str
    started_at: datetime | None
    ended_at: datetime | None
    created_at: datetime
