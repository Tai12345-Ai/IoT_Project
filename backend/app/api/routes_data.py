"""Lịch sử, tổng hợp, năng lượng, độ tin cậy, mô hình CO2, nhật ký."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import reports
from .deps import admin, check_room, check_zone, current_user, get_core

router = APIRouter()
MAX_RANGE_MS = 30 * 86_400_000


def _range(start: int, end: int):
    if end <= start or end - start > MAX_RANGE_MS:
        raise HTTPException(422, "khoảng thời gian phải dương và không quá 30 ngày")


@router.get("/zones/{zone_id}/telemetry")
async def telemetry(zone_id: str, start: int = Query(alias="from"), end: int = Query(alias="to"),
                    limit: int = Query(500, ge=1, le=2000), cursor: str | None = None,
                    core=Depends(get_core), user=Depends(current_user)):
    check_zone(core, zone_id)
    _range(start, end)
    try:
        after_ts, after_node = cursor.split("|", 1) if cursor else (start - 1, "")
        after_ts = int(after_ts)
    except ValueError:
        raise HTTPException(422, "cursor không hợp lệ") from None
    rows = core.db.all("SELECT * FROM telemetry WHERE zone_id=? AND ts<=? AND (ts, node_id) > (?, ?) "
                       "ORDER BY ts, node_id LIMIT ?", (zone_id, end, after_ts, after_node, limit))
    more = len(rows) == limit
    return {"items": rows, "next_cursor": f"{rows[-1]['ts']}|{rows[-1]['node_id']}" if more else None}


@router.get("/zones/{zone_id}/telemetry/aggregate")
async def aggregate(zone_id: str, start: int = Query(alias="from"), end: int = Query(alias="to"),
                    interval: int = Query(60, ge=10, le=86400),
                    core=Depends(get_core), user=Depends(current_user)):
    check_zone(core, zone_id)
    _range(start, end)
    interval = max(interval, (end - start) // 2_000_000 + 1)       # tối đa khoảng 2000 điểm
    return {"interval_s": interval, "items": reports.aggregate(core.db, zone_id, start, end, interval)}


@router.get("/energy/summary")
async def energy(days: int = Query(7, ge=1, le=90), price_vnd: float = Query(2500, ge=0),
                 core=Depends(get_core), user=Depends(current_user)):
    return reports.energy_summary(core.db, core.clock() - days * 86_400_000, price_vnd)


@router.get("/metrics/reliability")
async def reliability(hours: int = Query(168, ge=1, le=744), core=Depends(get_core), user=Depends(current_user)):
    end = core.clock()
    return reports.reliability(core, end - hours * 3_600_000, end)


class Intervention(BaseModel):
    note: str = Field(min_length=3, max_length=500)


@router.post("/metrics/interventions", status_code=201)
async def intervention(body: Intervention, core=Depends(get_core), user=Depends(admin)):
    core.audit(user["username"], "manual.intervention", core.s.room_id, {"note": body.note})
    return {"ok": True}


@router.get("/rooms/{room_id}/co2-model")
async def co2_model(room_id: str, core=Depends(get_core), user=Depends(current_user)):
    check_room(core, room_id)
    return reports.co2_state(core)


class WhatIf(BaseModel):
    people: float = Field(ge=0, le=300)
    minutes: int = Field(ge=1, le=240)
    ach: float = Field(ge=0, le=30)
    co2_start: float | None = Field(default=None, ge=300, le=5000)


@router.post("/rooms/{room_id}/co2-model/what-if")
async def what_if(room_id: str, body: WhatIf, core=Depends(get_core), user=Depends(current_user)):
    check_room(core, room_id)
    return reports.what_if(core, body.people, body.minutes, body.ach, body.co2_start)


@router.get("/audit")
async def audit(limit: int = Query(50, ge=1, le=200), cursor: int | None = None,
                core=Depends(get_core), user=Depends(admin)):
    rows = core.db.all("SELECT * FROM audit_log WHERE id < ? ORDER BY id DESC LIMIT ?", (cursor or 1 << 62, limit))
    return {"items": rows, "next_cursor": rows[-1]["id"] if len(rows) == limit else None}


@router.get("/ingest/rejects")
async def rejects(limit: int = Query(50, ge=1, le=200), core=Depends(get_core), user=Depends(admin)):
    return {"items": core.db.all("SELECT * FROM ingest_rejects ORDER BY id DESC LIMIT ?", (limit,))}
