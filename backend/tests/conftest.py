import json

import pytest
from app.config import Settings
from app.core import Core
from app.db import Database

START = 1_800_000_000_000


class Rig:
    """Core với đồng hồ giả và node ảo trả ACK, không cần broker."""

    def __init__(self, settings):
        self.now = START
        self.sent, self.events, self.seq = [], [], {}
        self.core = Core(Database(":memory:"), settings, publish=self._publish,
                         emit=lambda kind, data: self.events.append((kind, data)), clock=lambda: self.now)
        self.db = self.core.db

    def _publish(self, topic, payload, qos=1, retain=False):
        self.sent.append((topic, payload, qos, retain))

    def send(self, node, kind, body, retained=False):
        payload = body if isinstance(body, bytes) else json.dumps({"v": 1, "node": node, **body}).encode()
        self.core.handle_message(f"classtwin/v1/R101/{node}/{kind}", payload, retained)

    def telemetry(self, node="node-z1", **values):
        self.seq[node] = self.seq.get(node, 0) + 1
        body = dict(boot_id="b1", seq=self.seq[node], ts=self.now, temp_c=26.0 + self.seq[node] % 2 * 0.1,
                    rh=60.0, lux=200.0, presence=True)
        body.update(values)
        self.send(node, "telemetry", body)

    def commands(self, node=None):
        return [p for t, p, *_ in self.sent if t.endswith("/cmd") and (node is None or f"/{node}/" in t)]

    def ack_all(self):
        done = getattr(self, "_acked", set())
        for command in self.commands():
            if command["cmd_id"] not in done:
                done.add(command["cmd_id"])
                row = self.core.commands.get(command["cmd_id"])
                self.send(row["node_id"], "cmd/ack",
                          {"cmd_id": command["cmd_id"], "result": "ok", command["actuator"]: command["value"]})
        self._acked = done

    def advance(self, seconds, step=1):
        for _ in range(int(seconds / step)):
            self.now += step * 1000
            self.core.tick()

    def run(self, seconds, nodes=("node-z1",), period=10, **values):
        for _ in range(int(seconds / period)):
            self.now += period * 1000
            for node in nodes:
                self.telemetry(node, **values)
            self.ack_all()
            self.core.tick()

    def actuator(self, actuator_id):
        return self.db.one("SELECT * FROM actuators WHERE id=?", (actuator_id,))

    def alerts(self, type_, active=True):
        extra = " AND status!='closed'" if active else ""
        return self.db.all(f"SELECT * FROM alerts WHERE type=?{extra}", (type_,))


def make_settings(**changes):
    return Settings(db_path=":memory:", mqtt_enabled=0, admin_password="admin-pass-123",
                    viewer_password="viewer-pass-123", **changes)


@pytest.fixture
def rig():
    return Rig(make_settings())
