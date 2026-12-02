"""Phụ thuộc dùng chung: lấy Core, xác thực, phân quyền.

Tất cả phải là `async def`: hàm đồng bộ bị FastAPI đẩy sang threadpool và dùng chung kết nối SQLite.
"""
from fastapi import Depends, HTTPException, Request

from ..auth import session_user

COOKIE = "ct_session"


async def get_core(request: Request):
    return request.app.state.core


def token_from(request) -> str | None:
    header = request.headers.get("authorization", "")
    return header[7:] if header.lower().startswith("bearer ") else request.cookies.get(COOKIE)


async def current_user(request: Request, core=Depends(get_core)) -> dict:
    user = session_user(core.db, token_from(request), core.clock())
    if not user:
        raise HTTPException(401, "chưa đăng nhập")
    return user


async def admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "chỉ quản trị viên được thao tác")
    return user


def check_room(core, room_id: str):
    if room_id != core.s.room_id:
        raise HTTPException(404, "không có phòng này")


def check_zone(core, zone_id: str):
    if not core.db.one("SELECT 1 FROM zones WHERE id=?", (zone_id,)):
        raise HTTPException(404, "không có khu vực này")
