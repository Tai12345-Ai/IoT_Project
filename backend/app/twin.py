"""Trạng thái chạy của Digital Twin (giữ trong bộ nhớ, dựng lại từ CSDL khi khởi động)."""
from dataclasses import dataclass, field

from .domain.quality import QualityTracker
from .domain.rules import Demand
from .domain.thresholds import ThresholdState


@dataclass
class ZoneRuntime:
    id: str
    values: dict = field(default_factory=dict)       # metric -> (giá trị, chất lượng, ts)
    last_live_ts: int = 0                            # ts mẫu trực tiếp mới nhất
    presence_at: int | None = None                   # lần cuối nhận thông tin hiện diện
    last_presence: int | None = None                 # lần cuối thấy có người
    occupied: bool | None = None
    vacant_since: int | None = None
    demand: Demand = field(default_factory=Demand)
    thresholds: dict[str, ThresholdState] = field(default_factory=dict)
    waste_since: dict[str, int] = field(default_factory=dict)

    def good(self, metric: str) -> float | None:
        entry = self.values.get(metric)
        return entry[0] if entry and entry[1] == "good" else None


@dataclass
class NodeRuntime:
    id: str
    quality: QualityTracker = field(default_factory=QualityTracker)


def build_snapshot(core) -> dict:
    db, now = core.db, core.clock()
    room = db.one("SELECT * FROM rooms WHERE id=?", (core.s.room_id,))
    zones = []
    for z in db.all("SELECT * FROM zones WHERE room_id=? ORDER BY position, id", (room["id"],)):
        rt = core.zone(z["id"])
        nodes = db.all("SELECT id, kind, status, last_seen, fw, uptime_s FROM nodes WHERE zone_id=? ORDER BY id",
                       (z["id"],))
        online = any(n["status"] == "online" for n in nodes)
        actuators = []
        for a in db.all("SELECT * FROM actuators WHERE zone_id=? ORDER BY id", (z["id"],)):
            last = core.commands.last(a["id"])
            node_online = any(n["id"] == a["node_id"] and n["status"] == "online" for n in nodes)
            override = a["override_until"] if (a["override_until"] or 0) > now else None
            if not node_online:
                sync = "offline"
            elif last and last["status"] == "pending":
                sync = "pending"
            elif a["desired"] is None or a["desired"] == a["reported"]:
                sync = "in_sync"
            elif last and last["status"] in ("timeout", "rejected", "expired"):
                sync = "failed"
            else:
                sync = "out_of_sync"
            actuators.append(dict(id=a["id"], type=a["type"], reported=a["reported"], desired=a["desired"],
                                  source=a["desired_source"], reason=a["desired_reason"],
                                  override_until=override, sync=sync))
        zones.append(dict(
            id=z["id"], name=z["name"], role=z["role"], online=online, nodes=nodes, actuators=actuators,
            occupancy="unknown" if rt.occupied is None else ("occupied" if rt.occupied else "vacant"),
            vacant_since=rt.vacant_since,
            reported={m: dict(value=v[0], quality=v[1] if online else "stale", ts=v[2])
                      for m, v in rt.values.items()},
            natural_bright=rt.demand.bright))
    counts = db.all("SELECT severity, COUNT(*) n FROM alerts WHERE status!='closed' GROUP BY severity")
    co2 = core.room_co2()
    return dict(room=dict(id=room["id"], name=room["name"], mode=room["mode"], mode_source=room["mode_source"],
                          mode_changed_at=room["mode_changed_at"], co2_ppm=co2[0] if co2 else None,
                          co2_zone=co2[1] if co2 else None,
                          auto_paused_until=room["auto_paused_until"]
                          if (room["auto_paused_until"] or 0) > now else None),
                zones=zones, alert_counts={c["severity"]: c["n"] for c in counts}, server_time=now)
