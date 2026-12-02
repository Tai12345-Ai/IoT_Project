from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..auth import create_session, drop_session, verify_password
from .deps import COOKIE, current_user, get_core, token_from

router = APIRouter()


class Login(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=200)


@router.post("/auth/login")
async def login(body: Login, request: Request, response: Response, core=Depends(get_core)):
    limiter, now = request.app.state.limiter, core.clock()
    key = request.client.host if request.client else "?"
    if limiter.blocked(key, now):
        raise HTTPException(429, "sai quá nhiều lần, thử lại sau 1 phút")
    user = core.db.one("SELECT * FROM users WHERE username=?", (body.username,))
    if not user or not verify_password(body.password, user["pw_hash"]):
        limiter.fail(key, now)
        core.audit(body.username, "login.failed", key)
        raise HTTPException(401, "sai tên đăng nhập hoặc mật khẩu")
    token = create_session(core.db, user["id"], now, core.s.session_ttl_s)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=core.s.session_ttl_s)
    core.audit(user["username"], "login", key)
    return {"token": token, "username": user["username"], "role": user["role"]}


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response, core=Depends(get_core)):
    drop_session(core.db, token_from(request))
    response.delete_cookie(COOKIE)


@router.get("/auth/me")
async def me(user=Depends(current_user)):
    return {"username": user["username"], "role": user["role"]}


@router.get("/health")
async def health(request: Request, core=Depends(get_core)):
    bridge = request.app.state.bridge
    return {"status": "ok", "mqtt_connected": bool(bridge and bridge.connected), "time": core.clock()}
