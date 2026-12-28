"""ClassTwin Core: ghép ingest, Twin, luật điều khiển, phân tích và lệnh.

Không phụ thuộc MQTT hay HTTP: `publish`, `emit`, `clock` được tiêm từ ngoài để kiểm thử.
"""
import json
import time

from .alerts import AlertStore
from .commands import CommandDispatcher
from .config import Settings
from .control import ControlMixin
from .db import Database
from .domain.forecast import Co2Forecaster
from .domain.quality import QualityTracker
from .engine import EngineMixin
from .ingest import IngestMixin
from .seed import seed
from .twin import NodeRuntime, ZoneRuntime


class Core(IngestMixin, EngineMixin, ControlMixin):
    def __init__(self, db: Database, settings: Settings, publish=None, emit=None, clock=None):
        monotonic = clock or (lambda: time.monotonic_ns() // 1_000_000)
        self.db, self.s = db, settings
        self.publish = publish or (lambda *a, **k: None)
        self._emit = emit or (lambda *a, **k: None)
        self.clock = clock or (lambda: int(time.time() * 1000))
        self.alerts = AlertStore(db, self.emit, self.clock)
        self.commands = CommandDispatcher(db, settings, lambda *a, **k: self.publish(*a, **k),
                                          self.emit, self.alerts, self.clock, monotonic)
        self.zones: dict[str, ZoneRuntime] = {}
        self.nodes: dict[str, NodeRuntime] = {}
        self.forecaster = Co2Forecaster(settings.forecast_window_s, settings.forecast_min_samples)
        self.forecast = None
        self.forecast_raised_at = 0
        self.temp_mismatch_since = None
        self.duplicates = 0
        self.last_snapshot = ""
        self.last_purge = 0
        seed(db, settings, self.clock())
        self.restore()

    def emit(self, kind: str, data):
        self._emit(kind, data)

    def zone(self, zone_id: str) -> ZoneRuntime:
        return self.zones.setdefault(zone_id, ZoneRuntime(zone_id))

    def node(self, node_id: str) -> NodeRuntime:
        return self.nodes.setdefault(node_id, NodeRuntime(node_id, QualityTracker(self.s.telemetry_s)))

    def audit(self, actor: str, action: str, target: str | None = None, detail=None):
        self.db.insert("audit_log", dict(ts=self.clock(), actor=actor, action=action, target=target,
                                         detail=json.dumps(detail, ensure_ascii=False) if detail else None))

    def restore(self):
        """Sau khi khởi động lại: mọi node coi là offline cho tới khi có bản tin mới."""
        now = self.clock()
        self.db.execute("UPDATE nodes SET status='offline'")
        for z in self.db.all("SELECT id FROM zones"):
            rt = self.zone(z["id"])
            seen = self.db.one("SELECT MAX(ts) t FROM telemetry WHERE zone_id=? AND presence=1 AND ts>?",
                               (z["id"], now - self.s.t_hold_s * 1000))
            rt.last_presence = seen["t"]
        recent = self.db.all("SELECT ts, co2_ppm FROM telemetry WHERE ts>? AND json_extract(quality,'$.co2_ppm')="
                             "'good' ORDER BY ts", (now - self.s.forecast_window_s * 1000,))
        for row in recent:
            self.forecaster.add(row["ts"], row["co2_ppm"])
        # Lệnh đang chờ từ phiên trước không còn ý nghĩa.
        self.db.execute("UPDATE commands SET status='expired' WHERE status='pending'")
