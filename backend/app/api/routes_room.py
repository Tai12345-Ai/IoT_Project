"""Twin, mode, lệnh thủ công, tạm dừng tự động, cảnh báo, lệnh."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..twin import build_snapshot
from .deps import admin, check_room, current_user, get_core

router = APIRouter()


class ModeBody(BaseModel):
    mode: str


class CommandBody(BaseModel):
    value: int
    duration_min: int | None = Field(default=None, ge=1, le=240)


class PauseBody(BaseModel):
    minutes: int = Field(ge=0, le=240)


@router.get("/rooms/{room_id}/twin")
async def twin(room_id: str, core=Depends(get_core), user=Depends(current_user)):
    check_room(core, room_id)
    return build_snapshot(core)


@router.put("/rooms/{room_id}/mode")
async def mode(room_id: str, body: ModeBody, core=Depends(get_core), user=Depends(admin)):
    check_room(core, room_id)
    core.set_mode(body.mode, "manual", user["username"])
    core.evaluate()
    return build_snapshot(core)


@router.put("/rooms/{room_id}/automation")
async def automation(room_id: str, body: PauseBody, core=Depends(get_core), user=Depends(admin)):
    check_room(core, room_id)
    core.set_pause(body.minutes, user["username"])
    return build_snapshot(core)


@router.post("/actuators/{actuator_id}/commands", status_code=202)
async def command(actuator_id: str, body: CommandBody, core=Depends(get_core), user=Depends(admin)):
    cmd_id = core.manual_command(actuator_id, body.value, body.duration_min, user["username"])
    core.evaluate()
    return core.commands.get(cmd_id)


@router.delete("/actuators/{actuator_id}/override", status_code=204)
async def clear_override(actuator_id: str, core=Depends(get_core), user=Depends(admin)):
    core.clear_override(actuator_id, user["username"])


@router.get("/commands")
async def commands(limit: int = Query(50, ge=1, le=200), cursor: int | None = None,
                   core=Depends(get_core), user=Depends(admin)):
    rows = core.db.all("SELECT rowid AS id, * FROM commands WHERE rowid < ? ORDER BY rowid DESC LIMIT ?",
                       (cursor or 1 << 62, limit))
    return {"items": rows, "next_cursor": rows[-1]["id"] if len(rows) == limit else None}


@router.get("/commands/{cmd_id}")
async def one_command(cmd_id: str, core=Depends(get_core), user=Depends(admin)):
    row = core.commands.get(cmd_id)
    if not row:
        raise HTTPException(404, "không có lệnh này")
    return row


@router.get("/alerts")
async def alerts(status: str | None = None, zone: str | None = None, limit: int = Query(50, ge=1, le=200),
                 cursor: int | None = None, core=Depends(get_core), user=Depends(current_user)):
    where, params = ["id < ?"], [cursor or 1 << 62]
    if status == "active":
        where.append("status != 'closed'")
    elif status:
        where.append("status = ?")
        params.append(status)
    if zone:
        where.append("zone_id = ?")
        params.append(zone)
    rows = core.db.all(f"SELECT * FROM alerts WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
                       (*params, limit))
    return {"items": rows, "next_cursor": rows[-1]["id"] if len(rows) == limit else None}


@router.post("/alerts/{alert_id}/ack", status_code=204)
async def ack(alert_id: int, core=Depends(get_core), user=Depends(admin)):
    if not core.alerts.ack(alert_id, user["username"]):
        raise HTTPException(409, "cảnh báo không ở trạng thái mở")
    core.audit(user["username"], "alert.ack", str(alert_id))


@router.post("/alerts/{alert_id}/close", status_code=204)
async def close(alert_id: int, core=Depends(get_core), user=Depends(admin)):
    core.alerts.close_id(alert_id)
    core.audit(user["username"], "alert.close", str(alert_id))
