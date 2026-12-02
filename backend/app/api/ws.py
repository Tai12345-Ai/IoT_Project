"""WebSocket đẩy sự kiện xuống trình duyệt."""
import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..auth import session_user
from ..twin import build_snapshot
from .deps import token_from

router = APIRouter()


class Hub:
    def __init__(self):
        self.queues: set[asyncio.Queue] = set()

    def broadcast(self, kind: str, data):
        for queue in list(self.queues):
            if not queue.full():
                queue.put_nowait({"type": kind, "data": data})


@router.websocket("/ws")
async def websocket(socket: WebSocket):
    core, hub = socket.app.state.core, socket.app.state.hub
    token = token_from(socket) or socket.query_params.get("token")
    if not session_user(core.db, token, core.clock()):
        return await socket.close(code=4401)
    await socket.accept()
    queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    queue.put_nowait({"type": "twin.update", "data": build_snapshot(core)})
    hub.queues.add(queue)

    async def sender():
        while True:
            await socket.send_json(await queue.get())

    task = asyncio.create_task(sender())
    try:
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        hub.queues.discard(queue)
