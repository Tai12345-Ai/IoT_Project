"""Thao tác của người dùng: đổi mode, lệnh thủ công, tạm dừng tự động, cấu hình xuống node."""

MODES = ("lecture", "presentation", "group", "empty")


class ControlError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class ControlMixin:
    def set_mode(self, mode: str, source: str, user: str):
        if mode not in MODES:
            raise ControlError(422, "mode không hợp lệ")
        self.db.execute("UPDATE rooms SET mode=?, mode_source=?, mode_changed_by=?, mode_changed_at=? WHERE id=?",
                        (mode, source, user, self.clock(), self.s.room_id))
        self.audit(user, "mode.set", self.s.room_id, {"mode": mode, "source": source})
        if mode != "empty":
            self.alerts.close("mode_suggestion")
        self.publish_config()

    def manual_command(self, actuator_id: str, value: int, minutes: int | None, user: str) -> str:
        actuator = self.db.one("SELECT a.*, n.status FROM actuators a JOIN nodes n ON n.id=a.node_id "
                               "WHERE a.id=?", (actuator_id,))
        if not actuator:
            raise ControlError(404, "không có thiết bị này")
        limit = 100 if actuator["type"] == "light" else 1
        if not 0 <= value <= limit:
            raise ControlError(422, f"giá trị phải trong 0..{limit}")
        if actuator["status"] != "online":
            raise ControlError(409, "node đang offline, không thể gửi lệnh")
        minutes = minutes or self.s.override_default_min
        self.db.execute("UPDATE actuators SET override_value=?, override_until=?, override_by=?, desired=?, "
                        "desired_source='override', desired_reason=? WHERE id=?",
                        (value, self.clock() + minutes * 60_000, user, value,
                         "Lệnh thủ công của quản trị viên", actuator_id))
        self.audit(user, "override.set", actuator_id, {"value": value, "minutes": minutes})
        return self.commands.send(actuator, value, "override", user)

    def clear_override(self, actuator_id: str, user: str):
        done = self.db.execute("UPDATE actuators SET override_value=NULL, override_until=NULL, override_by=NULL "
                               "WHERE id=? AND override_until IS NOT NULL", (actuator_id,)).rowcount
        if not done:
            raise ControlError(404, "thiết bị không có override")
        self.audit(user, "override.clear", actuator_id)
        self.evaluate()

    def set_pause(self, minutes: int, user: str):
        """FR-06: tạm vô hiệu hóa tự động điều khiển cho cả phòng. minutes=0 để bật lại."""
        until = self.clock() + minutes * 60_000 if minutes else None
        self.db.execute("UPDATE rooms SET auto_paused_until=? WHERE id=?", (until, self.s.room_id))
        self.audit(user, "automation.pause" if minutes else "automation.resume", self.s.room_id,
                   {"minutes": minutes})
        self.evaluate()

    def publish_config(self, node_id: str | None = None):
        """Cấu hình retained để node tự áp dụng luật khi mất kết nối (REL-03)."""
        mode = self.db.one("SELECT mode FROM rooms WHERE id=?", (self.s.room_id,))["mode"]
        rows = self.db.all("SELECT n.id, z.role FROM nodes n JOIN zones z ON z.id=n.zone_id WHERE z.room_id=?",
                           (self.s.room_id,))
        for row in rows:
            if node_id and row["id"] != node_id:
                continue
            policy = self.db.one("SELECT light_pct, bright_light_pct, fan_on_c, fan_on_co2 FROM mode_policies "
                                 "WHERE mode=? AND zone_role=?", (mode, row["role"]))
            self.publish(f"classtwin/v1/{self.s.room_id}/{row['id']}/config",
                         {"v": 1, "mode": mode, "telemetry_s": self.s.telemetry_s,
                          "t_hold_s": self.s.t_hold_s, "policy": policy}, qos=1, retain=True)
