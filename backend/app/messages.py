"""Hợp đồng dữ liệu MQTT, phiên bản 1."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Msg(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)
    v: Literal[1]
    node: str


class Telemetry(_Msg):
    boot_id: str = Field(max_length=32)
    seq: int = Field(ge=0)
    ts: int | None = None            # ms UTC; null khi thiết bị chưa đồng bộ giờ
    temp_c: float | None = None
    rh: float | None = None
    co2_ppm: float | None = None
    lux: float | None = None
    light_pct: float | None = None
    presence: bool | None = None
    warmup: bool = False             # CO2 đang làm nóng
    buffered: bool = False
    sim: bool = False


class State(_Msg):
    light: int | None = Field(default=None, ge=0, le=100)
    fan: int | None = Field(default=None, ge=0, le=1)
    boot_id: str | None = None
    uptime_s: int | None = None
    reset_reason: str | None = None
    fw: str | None = None


class Event(_Msg):
    type: Literal["presence", "button"]
    ts: int | None = None


class Status(_Msg):
    status: Literal["online", "offline"]


class Ack(_Msg):
    cmd_id: str
    result: Literal["ok", "rejected", "expired"]
    light: int | None = Field(default=None, ge=0, le=100)
    fan: int | None = Field(default=None, ge=0, le=1)


SCHEMAS = {"telemetry": Telemetry, "state": State, "event": Event, "status": Status, "cmd/ack": Ack}
