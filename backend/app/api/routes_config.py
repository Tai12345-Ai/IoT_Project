"""Cấu hình ngưỡng, chính sách mode, phòng, khu vực và node."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..seed import add_node, add_thresholds
from .deps import admin, check_room, check_zone, current_user, get_core

router = APIRouter()
Role = Literal["front", "middle", "back"]


class Threshold(BaseModel):
    metric: Literal["co2_ppm", "temp_c", "rh", "lux", "light_pct"]
    warn_hi: float | None = None
    crit_hi: float | None = None
    warn_lo: float | None = None
    crit_lo: float | None = None
    hysteresis: float = Field(0, ge=0)
    confirm_samples: int = Field(3, ge=1, le=100)
    confirm_s: int = Field(0, ge=0, le=3600)


class Policy(BaseModel):
    zone_role: Role
    light_pct: int = Field(ge=0, le=100)
    bright_light_pct: int = Field(ge=0, le=100)
    fan_on_c: float | None = Field(None, ge=15, le=45)
    fan_on_co2: float | None = Field(None, ge=500, le=3000)


class Room(BaseModel):
    volume_m3: float = Field(gt=1, le=10000)
    outdoor_co2_ppm: float = Field(ge=350, le=600)


class Calibration(BaseModel):
    light_gain_lux: float = Field(ge=0, le=5000)
    light_gain_pct: float = Field(ge=0, le=100)


class NewNode(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{3,30}$")
    zone_id: str = Field(pattern=r"^[A-Za-z0-9-]{1,20}$")
    zone_name: str | None = Field(None, max_length=60)
    zone_role: Role = "middle"
    has_fan: bool = False


def _update(core, table: str, values: dict, where: str, params: tuple):
    assignments = ", ".join(f"{k}=?" for k in values)
    core.db.execute(f"UPDATE {table} SET {assignments} WHERE {where}", (*values.values(), *params))


def _thresholds(core, zone_id):
    return {"items": core.db.all("SELECT * FROM thresholds WHERE zone_id=? ORDER BY metric", (zone_id,))}


def _policies(core):
    return {"items": core.db.all("SELECT * FROM mode_policies ORDER BY mode, zone_role")}


@router.get("/zones")
async def zones(core=Depends(get_core), user=Depends(current_user)):
    return {"items": core.db.all("SELECT * FROM zones ORDER BY position, id")}


@router.get("/zones/{zone_id}/thresholds")
async def thresholds(zone_id: str, core=Depends(get_core), user=Depends(current_user)):
    check_zone(core, zone_id)
    return _thresholds(core, zone_id)


@router.put("/zones/{zone_id}/thresholds")
async def set_thresholds(zone_id: str, body: list[Threshold], core=Depends(get_core), user=Depends(admin)):
    check_zone(core, zone_id)
    for t in body:
        limits = [v for v in (t.crit_lo, t.warn_lo, t.warn_hi, t.crit_hi) if v is not None]
        if limits != sorted(limits):
            raise HTTPException(422, f"{t.metric}: cần crit_lo ≤ warn_lo ≤ warn_hi ≤ crit_hi")
    for t in body:
        core.db.insert("thresholds", dict(zone_id=zone_id, **t.model_dump()), or_ignore=True)
        _update(core, "thresholds", t.model_dump(exclude={"metric"}), "zone_id=? AND metric=?", (zone_id, t.metric))
        core.zone(zone_id).thresholds.pop(t.metric, None)
        core.alerts.close("threshold", zone=zone_id, metric=t.metric)
    core.audit(user["username"], "thresholds.update", zone_id, [t.model_dump() for t in body])
    return _thresholds(core, zone_id)


@router.get("/policies")
async def policies(core=Depends(get_core), user=Depends(current_user)):
    return _policies(core)


@router.put("/policies/{mode}")
async def set_policy(mode: Literal["lecture", "presentation", "group"], body: list[Policy],
                     core=Depends(get_core), user=Depends(admin)):
    for p in body:
        _update(core, "mode_policies", p.model_dump(exclude={"zone_role"}), "mode=? AND zone_role=?",
                (mode, p.zone_role))
    core.audit(user["username"], "policy.update", mode, [p.model_dump() for p in body])
    core.publish_config()
    core.evaluate()
    return _policies(core)


@router.put("/rooms/{room_id}")
async def set_room(room_id: str, body: Room, core=Depends(get_core), user=Depends(admin)):
    check_room(core, room_id)
    _update(core, "rooms", body.model_dump(), "id=?", (room_id,))
    core.audit(user["username"], "room.update", room_id, body.model_dump())
    return core.db.one("SELECT * FROM rooms WHERE id=?", (room_id,))


@router.put("/zones/{zone_id}/calibration")
async def calibrate(zone_id: str, body: Calibration, core=Depends(get_core), user=Depends(admin)):
    check_zone(core, zone_id)
    _update(core, "zones", body.model_dump(), "id=?", (zone_id,))
    core.audit(user["username"], "zone.calibrate", zone_id, body.model_dump())
    return core.db.one("SELECT * FROM zones WHERE id=?", (zone_id,))


@router.get("/nodes")
async def nodes(core=Depends(get_core), user=Depends(current_user)):
    return {"items": core.db.all("SELECT * FROM nodes ORDER BY id")}


@router.post("/nodes", status_code=201)
async def create_node(body: NewNode, core=Depends(get_core), user=Depends(admin)):
    """NFR-11: thêm node hoặc khu vực bằng cấu hình, không sửa mã."""
    if core.db.one("SELECT 1 FROM nodes WHERE id=?", (body.id,)):
        raise HTTPException(409, "node đã tồn tại")
    if not core.db.one("SELECT 1 FROM zones WHERE id=?", (body.zone_id,)):
        position = core.db.one("SELECT IFNULL(MAX(position),0)+1 p FROM zones")["p"]
        core.db.insert("zones", dict(id=body.zone_id, room_id=core.s.room_id, role=body.zone_role,
                                     name=body.zone_name or body.zone_id, position=position))
        add_thresholds(core.db, body.zone_id)
    add_node(core.db, body.id, body.zone_id, "simulated", body.has_fan, core.clock())
    core.audit(user["username"], "node.create", body.id, body.model_dump())
    return {"id": body.id, "next_step": "Thêm id vào NODES trong .env rồi chạy lại docker compose up -d "
                                        "để broker cấp tài khoản MQTT."}
