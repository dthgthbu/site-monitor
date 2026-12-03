from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SiteCreate(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class SiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    created_at: datetime


class SiteStatusRead(SiteRead):
    status: str = "unknown"
    status_code: int | None = None
    response_time_ms: float | None = None
    checked_at: datetime | None = None
    error: str | None = None
