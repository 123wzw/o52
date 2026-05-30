from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ContentType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    FILE_PATH = "file_path"


class ClipCategory(str, Enum):
    CODE = "code"
    URL = "url"
    EMAIL = "email"
    PHONE = "phone"
    SENSITIVE = "sensitive"
    IP_ADDRESS = "ip_address"
    PLAIN_TEXT = "plain_text"


class ClipboardEntry(BaseModel):
    id: Optional[str] = None
    user_id: str
    device_id: str
    content_type: ContentType
    content: str
    categories: list[ClipCategory] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ClipSyncMessage(BaseModel):
    action: str
    user_id: str
    device_id: str
    content_type: ContentType
    content: str
    metadata: dict = Field(default_factory=dict)


class SearchResult(BaseModel):
    total: int
    entries: list[ClipboardEntry]


class MeltCurveRequest(BaseModel):
    temperatures: list[float]
    fluorescence: list[float]
    sample_name: str = Field(default="Sample")
    smooth_window: int = Field(default=3, ge=1, le=11)
    prominence_threshold: float = Field(default=0.1, ge=0.001, le=1.0)

    @field_validator("temperatures", "fluorescence")
    @classmethod
    def check_non_empty(cls, v):
        if len(v) < 5:
            raise ValueError("Need at least 5 data points")
        return v

    @field_validator("temperatures", "fluorescence")
    @classmethod
    def check_length_match(cls, v, values):
        if "fluorescence" in values.data:
            if len(v) != len(values.data["fluorescence"]):
                raise ValueError("Temperature and fluorescence arrays must have same length")
        return v


class MeltPeak(BaseModel):
    tm: float
    peak_height: float
    peak_width: Optional[float] = None
    start_temp: Optional[float] = None
    end_temp: Optional[float] = None


class MeltCurveResponse(BaseModel):
    sample_name: str
    temperatures: list[float]
    raw_fluorescence: list[float]
    negative_derivative: list[float]
    smoothed_derivative: list[float]
    peaks: list[MeltPeak]
    analysis_metadata: dict = Field(default_factory=dict)
