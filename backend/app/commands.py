"""Gửi lệnh, chờ ACK, gửi lại một lần, hết hạn."""
import uuid

from .config import Settings
from .db import Database

RETRY_BACKOFF_MS = 30_000


class CommandDispatcher:
    def __init__(self, db: Database, settings: Settings, publish, emit, alerts, clock, monotonic):
        self.db, self.s = db, settings
        self.publish, self.emit, self.alerts, self.clock = publish, emit, alerts, clock
        self.monotonic = monotonic
        self.started: dict[str, int] = {}       # mốc đơn điệu để đo trễ, không bị chỉnh giờ ảnh hưởng

    def get(self, cmd_id: str) -> dict | None:
        return self.db.one("SELECT * FROM commands WHERE cmd_id=?", (cmd_id,))

    def last(self, actuator_id: str) -> dict | None:
        return self.db.one("SELECT * FROM commands WHERE actuator_id=? ORDER BY rowid DESC LIMIT 1",
                           (actuator_id,))

    def should_send(self, actuator_id: str, value: int) -> bool:
        last = self.last(actuator_id)
        if not last or last["value"] != value:
            return True
        if last["status"] == "pending":
            return False
        if last["status"] in ("timeout", "rejected", "expired"):
            return self.clock() - last["sent_at"] >= RETRY_BACKOFF_MS
        return True

    def send(self, actuator: dict, value: int, source: str, user: str | None = None) -> str:
        now = self.clock()
        self.db.execute("UPDATE commands SET status='superseded' WHERE actuator_id=? AND status='pending'",
                        (actuator["id"],))
        cmd_id = uuid.uuid4().hex[:16]
        expires = now + self.s.cmd_ttl_s * 1000
        self.db.insert("commands", dict(cmd_id=cmd_id, actuator_id=actuator["id"], node_id=actuator["node_id"],
                                        value=value, source=source, requested_by=user, created_at=now,
                                        sent_at=now, expires_at=expires, status="pending"))
        self.started[cmd_id] = self.monotonic()
        self._publish(self.get(cmd_id))
        self.emit("command.update", self.get(cmd_id))
        return cmd_id

    def _publish(self, cmd: dict):
        node = cmd["node_id"]
        self.publish(f"classtwin/v1/{self.s.room_id}/{node}/cmd", {
            "v": 1, "cmd_id": cmd["cmd_id"], "actuator": cmd["actuator_id"].split(":")[1],
            "value": cmd["value"], "source": cmd["source"],
            "issued_at": cmd["sent_at"], "expires_at": cmd["expires_at"]}, qos=1, retain=False)

    def on_ack(self, node: str, ack) -> dict | None:
        cmd = self.get(ack.cmd_id)
        if not cmd or cmd["node_id"] != node or cmd["status"] not in ("pending", "timeout"):
            return None
        start = self.started.pop(ack.cmd_id, None)
        latency = None if start is None else max(0, self.monotonic() - start)
        self.db.execute("UPDATE commands SET status=?, acked_at=?, latency_ms=? WHERE cmd_id=?",
                        (ack.result, self.clock(), latency, ack.cmd_id))
        if ack.result == "ok":
            self.alerts.close("actuator_fault", node=node, metric=cmd["actuator_id"].split(":")[1])
        self.emit("command.update", self.get(ack.cmd_id))
        return cmd

    def tick(self):
        now = self.clock()
        for cmd in self.db.all("SELECT * FROM commands WHERE status='pending'"):
            if now - cmd["sent_at"] < self.s.ack_timeout_s * 1000:
                continue
            if cmd["attempts"] < 2:
                self.db.execute("UPDATE commands SET attempts=2, sent_at=?, expires_at=? WHERE cmd_id=?",
                                (now, now + self.s.cmd_ttl_s * 1000, cmd["cmd_id"]))
                self._publish(self.get(cmd["cmd_id"]))
                continue
            self.db.execute("UPDATE commands SET status='timeout' WHERE cmd_id=?", (cmd["cmd_id"],))
            node, actuator = cmd["actuator_id"].split(":")
            zone = self.db.one("SELECT zone_id FROM nodes WHERE id=?", (node,))["zone_id"]
            self.alerts.open("actuator_fault", f"Thiết bị {actuator} của {node} không phản hồi lệnh",
                             zone=zone, node=node, metric=actuator)
            self.emit("command.update", self.get(cmd["cmd_id"]))
