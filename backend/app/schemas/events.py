"""Versioned playback event schemas (schema_version = 1)."""

from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeviceType(StrEnum):
    DESKTOP = "desktop"
    MOBILE = "mobile"
    TABLET = "tablet"
    SMART_TV = "smart_tv"
    CONSOLE = "console"


class ConnectionType(StrEnum):
    WIFI = "wifi"
    G4 = "4g"
    G5 = "5g"
    G3 = "3g"
    ETHERNET = "ethernet"


class EventType(StrEnum):
    SESSION_START = "session_start"
    PLAY_REQUESTED = "play_requested"
    FIRST_FRAME = "first_frame"
    BUFFER_START = "buffer_start"
    BUFFER_END = "buffer_end"
    BITRATE_CHANGE = "bitrate_change"
    PAUSE = "pause"
    RESUME = "resume"
    SEEK_START = "seek_start"
    SEEK_END = "seek_end"
    ERROR = "error"
    HEARTBEAT = "heartbeat"
    SESSION_END = "session_end"


class EventContext(BaseModel):
    """Client and network context attached to each playback event."""

    model_config = ConfigDict(extra="ignore")

    device_type: DeviceType
    os: str = Field(min_length=1, max_length=64)
    os_version: str = Field(min_length=1, max_length=32)
    browser: str = Field(min_length=1, max_length=64)
    browser_version: str = Field(min_length=1, max_length=32)
    player_name: str = Field(min_length=1, max_length=64)
    player_version: str = Field(min_length=1, max_length=32)
    cdn: str = Field(min_length=1, max_length=32)
    region: str = Field(min_length=1, max_length=32)
    country: str = Field(min_length=2, max_length=8)
    isp: str = Field(min_length=1, max_length=64)
    connection_type: ConnectionType


class SessionStartPayload(BaseModel):
    autoplay: bool = False


class EmptyPayload(BaseModel):
    model_config = ConfigDict(extra="allow")


class BufferStartPayload(BaseModel):
    reason: Literal["initial", "seek", "stall"]


class BitrateChangePayload(BaseModel):
    from_kbps: int = Field(ge=0)
    to_kbps: int = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float = Field(gt=0, default=30.0)
    reason: Literal["abr_up", "abr_down", "manual"]


class SeekStartPayload(BaseModel):
    from_ms: int = Field(ge=0)


class SeekEndPayload(BaseModel):
    to_ms: int = Field(ge=0)


class ErrorPayload(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=1024)
    fatal: bool
    http_status: int | None = Field(default=None, ge=100, le=599)
    segment_url: str | None = Field(default=None, max_length=1024)


class HeartbeatPayload(BaseModel):
    bitrate_kbps: int = Field(ge=0)
    width: int = Field(ge=0)
    height: int = Field(ge=0)
    dropped_frames: int = Field(ge=0, default=0)
    buffer_len_ms: int = Field(ge=0, default=0)
    bandwidth_estimate_kbps: int = Field(ge=0, default=0)


class SessionEndPayload(BaseModel):
    reason: Literal["completed", "user_exit", "error", "timeout"]


PAYLOAD_VALIDATORS: dict[EventType, type[BaseModel]] = {
    EventType.SESSION_START: SessionStartPayload,
    EventType.PLAY_REQUESTED: EmptyPayload,
    EventType.FIRST_FRAME: EmptyPayload,
    EventType.BUFFER_START: BufferStartPayload,
    EventType.BUFFER_END: EmptyPayload,
    EventType.BITRATE_CHANGE: BitrateChangePayload,
    EventType.PAUSE: EmptyPayload,
    EventType.RESUME: EmptyPayload,
    EventType.SEEK_START: SeekStartPayload,
    EventType.SEEK_END: SeekEndPayload,
    EventType.ERROR: ErrorPayload,
    EventType.HEARTBEAT: HeartbeatPayload,
    EventType.SESSION_END: SessionEndPayload,
}


class PlaybackEventIn(BaseModel):
    """Single playback event in schema_version = 1."""

    event_id: UUID
    schema_version: Literal[1] = 1
    event_type: EventType
    session_id: UUID
    viewer_id: str = Field(min_length=1, max_length=128)
    video_id: str = Field(min_length=1, max_length=128)
    client_ts: int = Field(gt=0)
    seq: int = Field(ge=0)
    playhead_ms: int = Field(ge=0)
    context: EventContext
    payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_typed_payload(self) -> "PlaybackEventIn":
        """Validate payload shape against the event_type schema."""
        validator_cls = PAYLOAD_VALIDATORS[self.event_type]
        validated = validator_cls.model_validate(self.payload)
        self.payload = validated.model_dump()
        return self


class BatchIngestRequest(BaseModel):
    """Batch request containing raw event dicts for per-event validation."""

    events: list[dict[str, Any]] = Field(min_length=1, max_length=500)


class EventValidationError(BaseModel):
    """Per-event validation failure detail."""

    index: int
    event_id: str | None = None
    error: str


class BatchIngestResponse(BaseModel):
    """Response for POST /v1/events/batch."""

    accepted: int
    duplicates: int
    rejected: int
    errors: list[EventValidationError] = Field(default_factory=list)
