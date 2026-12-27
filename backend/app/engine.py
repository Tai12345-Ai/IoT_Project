"""Vòng đánh giá Twin: occupancy, mode, quyết định thiết bị, đồng bộ, công việc định kỳ."""
import json

from .analytics import AnalyticsMixin
from .domain.rules import Policy, decide, natural_light, occupancy, update_demand
from .twin import build_snapshot


class EngineMixin(AnalyticsMixin):
    def room_co2(self) -> tuple[float, str] | None:
        online = {r["zone_id"] for r in self.db.all("SELECT zone_id FROM nodes WHERE status='online'")}
        samples = [(z.values["co2_ppm"][2], z.good("co2_ppm"), z.id) for z in self.zones.values()
                   if z.id in online and z.good("co2_ppm") is not None]
        if not samples:
            return None
        _, value, zone = max(samples)
        return value, zone

    def evaluate(self):
        now = self.clock()
        room = self.db.one("SELECT * FROM rooms WHERE id=?", (self.s.room_id,))
        zones = self.db.all("SELECT * FROM zones WHERE room_id=?", (room["id"],))
        for z in zones:
            self._update_occupancy(z["id"], now)
        room = self._apply_empty_rules(room, [self.zone(z["id"]) for z in zones], now)
        co2 = self.room_co2()
        for z in zones:
            self._control_zone(room, z, co2[0] if co2 else None, now)
        self._broadcast()

    def _update_occupancy(self, zone_id: str, now: int):
        zone = self.zone(zone_id)
        online = self.db.one("SELECT 1 FROM nodes WHERE zone_id=? AND status='online'", (zone_id,))
        observed = bool(online and zone.presence_at and now - zone.presence_at < self.s.offline_s * 1000)
        before = zone.occupied
        zone.occupied = occupancy(observed, zone.last_presence, now, self.s.t_hold_s * 1000)
        if zone.occupied is not False:
            zone.vacant_since = None
        elif before is not False or zone.vacant_since is None:
            zone.vacant_since = zone.last_presence + self.s.t_hold_s * 1000 if zone.last_presence else now

    def _apply_empty_rules(self, room: dict, zones: list, now: int) -> dict:
        """BR-02: mọi zone trống đủ lâu thì sang Empty; có người trở lại chỉ đề xuất."""
        if room["mode"] != "empty":
            if zones and all(z.occupied is False for z in zones):
                since = max(max(z.vacant_since for z in zones), room["mode_changed_at"])
                if now - since >= self.s.t_empty_s * 1000:
                    self.set_mode("empty", "auto", "system")
                    return self.db.one("SELECT * FROM rooms WHERE id=?", (room["id"],))
        elif room["mode_source"] == "auto":
            if any(z.occupied for z in zones):
                self.alerts.open("mode_suggestion", "Có người trở lại: đề xuất chuyển sang chế độ Lecture", "info")
            else:
                self.alerts.close("mode_suggestion")
        return room

    def _control_zone(self, room: dict, z: dict, co2: float | None, now: int):
        zone = self.zone(z["id"])
        policy = Policy(**self.db.one("SELECT light_pct, bright_light_pct, fan_on_c, fan_on_co2 "
                                      "FROM mode_policies WHERE mode=? AND zone_role=?", (room["mode"], z["role"])))
        actuators = self.db.all("SELECT a.*, n.status AS node_status FROM actuators a "
                                "JOIN nodes n ON n.id=a.node_id WHERE a.zone_id=? ORDER BY a.id", (zone.id,))
        light_metric = next((m for m in ("lux", "light_pct") if zone.good(m) is not None), None)
        natural = None
        if light_metric:
            own = next((a["reported"] or 0 for a in actuators if a["type"] == "light"), 0)
            gain = z["light_gain_lux" if light_metric == "lux" else "light_gain_pct"]
            natural = natural_light(zone.good(light_metric), own, gain)
        temp = zone.good("temp_c")
        update_demand(zone.demand, policy, temp, co2, light_metric, natural)
        paused = (room["auto_paused_until"] or 0) > now
        for actuator in actuators:
            self.check_waste(zone, actuator)
            if actuator["node_status"] != "online":
                continue                      # không ra lệnh cho node offline
            override = actuator["override_value"] if (actuator["override_until"] or 0) > now else None
            decision = decide(actuator["type"], mode=room["mode"], policy=policy, demand=zone.demand,
                              occupied=zone.occupied, override=override, paused=paused,
                              temp_valid=temp is not None,
                              has_temp="temp_c" in zone.values,  # từng gửi nhiệt độ từ khi Core chạy
                              co2_valid=co2 is not None)
            self._apply_decision(actuator, decision, now)

    def _apply_decision(self, actuator: dict, decision, now: int):
        value, reported = decision.value, actuator["reported"]
        if value is None:                     # giữ nguyên trạng thái hiện tại
            self._store_desired(actuator["id"], reported, decision)
            return
        toggled_recently = now - (actuator["last_change_at"] or 0) < self.s.fan_min_toggle_s * 1000
        if actuator["type"] == "fan" and decision.source == "policy" and value != reported and toggled_recently:
            return                            # BR-03: quạt không đổi trạng thái quá nhanh
        self._store_desired(actuator["id"], value, decision)
        if value != reported and self.commands.should_send(actuator["id"], value):
            self.commands.send(actuator, value, "override" if decision.source == "override" else "auto")

    def _store_desired(self, actuator_id: str, value, decision):
        self.db.execute("UPDATE actuators SET desired=?, desired_source=?, desired_reason=? WHERE id=?",
                        (value, decision.source, decision.reason, actuator_id))

    def _broadcast(self):
        snapshot = build_snapshot(self)
        key = json.dumps({**snapshot, "server_time": 0}, sort_keys=True)
        if key != self.last_snapshot:
            self.last_snapshot = key
            self.emit("twin.update", snapshot)

    def tick(self):
        """Chạy mỗi giây: offline, hết hạn lệnh và override, đánh giá lại, dọn dữ liệu cũ."""
        now = self.clock()
        for node in self.db.all("SELECT id FROM nodes WHERE status='online' AND last_seen < ?",
                                (now - self.s.offline_s * 1000,)):
            self.mark_offline(node["id"])
        for a in self.db.all("SELECT id FROM actuators WHERE override_until IS NOT NULL AND override_until <= ?",
                             (now,)):
            self.db.execute("UPDATE actuators SET override_value=NULL, override_until=NULL, override_by=NULL "
                            "WHERE id=?", (a["id"],))
            self.audit("system", "override.expired", a["id"])
        self.commands.tick()
        self.evaluate()
        self.check_zone_mismatch()
        if now - self.last_purge >= 3_600_000:
            self.last_purge = now
            limit = now - self.s.retention_days * 86_400_000
            self.db.execute("DELETE FROM telemetry WHERE ts < ?", (limit,))
            self.db.execute("DELETE FROM ingest_rejects WHERE ts < ?", (limit,))
