"""Điểm vào FastAPI."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import routes_auth, routes_config, routes_data, routes_room, ws
from .auth import LoginLimiter
from .config import Settings
from .control import ControlError
from .core import Core
from .db import Database
from .mqtt_bridge import MqttBridge

log = logging.getLogger("classtwin")


def create_app(settings: Settings | None = None, clock=None, tick_s: float = 1.0) -> FastAPI:
    settings = settings or Settings()
    hub = ws.Hub()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.db_path)
        bridge = MqttBridge(settings, asyncio.get_running_loop()) if settings.mqtt_enabled else None
        core = Core(db, settings, publish=bridge.publish if bridge else None, emit=hub.broadcast, clock=clock)
        app.state.core, app.state.bridge = core, bridge
        if not db.one("SELECT 1 FROM users"):
            log.warning("Chưa có tài khoản: đặt ADMIN_PASSWORD và VIEWER_PASSWORD")
        if bridge:
            bridge.start(core)

        async def ticker():
            while True:
                await asyncio.sleep(tick_s)
                try:
                    core.tick()
                except Exception:
                    log.exception("Lỗi trong tick")

        task = asyncio.create_task(ticker()) if tick_s else None
        yield
        if task:
            task.cancel()
        if bridge:
            bridge.stop()
        db.close()

    app = FastAPI(title="ClassTwin Core", version="1.0.0", lifespan=lifespan)
    app.state.hub, app.state.limiter = hub, LoginLimiter()

    @app.exception_handler(ControlError)
    async def control_error(request: Request, error: ControlError):
        return JSONResponse({"detail": error.message}, status_code=error.status)

    for module in (routes_auth, routes_room, routes_data, routes_config):
        app.include_router(module.router, prefix="/api/v1")
    app.include_router(ws.router)

    web = Path(settings.web_dir)
    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app()
