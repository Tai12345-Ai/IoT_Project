"""Tiếp nhận bản tin MQTT: kiểm tra, khử trùng lặp, lưu, cập nhật Twin."""
import json
import re

from pydantic import ValidationError

from .domain.quality import RANGES
from .messages import SCHEMAS

TOPIC = re.compile(r"^classtwin/v1/([^/]+)/([^/]+)/(telemetry|state|event|status|cmd/ack)$")
MAX_PAYLOAD = 2048
MAX_FUTURE_MS = 120_000
MAX_AGE_MS = 31 * 86_400_000


class IngestMixin:
    def handle_message(self, topic: str, payload: bytes, retained: bool = False):
        match = TOPIC.match(topic)
        if not match:
            return self.reject(topic, "topic không hợp lệ", payload)
        room, node_id, kind = match.groups()
        node = self.db.one("SELECT n.*, z.room_id FROM nodes n JOIN zones z ON z.id=n.zone_id WHERE n.id=?",
                           (node_id,))
        if not node or node["room_id"] != room:
            return self.reject(topic, "node chưa đăng ký", payload)
        if len(payload) > MAX_PAYLOAD:
            return self.reject(topic, "bản tin quá lớn", payload)
        try:
            message = SCHEMAS[kind].model_validate(json.loads(payload))
        except (ValueError, ValidationError) as error:
            return self.reject(topic, f"sai định dạng: {str(error).splitlines()[0]}", payload)
        if message.node != node_id:
            return self.reject(topic, "node trong bản tin khác topic", payload)
        getattr(self, "_on_" + kind.replace("cmd/", ""))(node, message, retained)

    def reject(self, topic: str, reason: str, payload: bytes):
        self.db.insert("ingest_rejects", dict(ts=self.clock(), topic=topic[:200], reason=reason[:200],
                                              payload=payload[:300].decode("utf-8", "replace")))

    def _on_telemetry(self, node, m, retained):
        now = self.clock()
        topic = f"classtwin/v1/{node['room_id']}/{node['id']}/telemetry"
        if m.ts is None and m.buffered:
            return self.reject(topic, "mẫu đệm không có timestamp", m.model_dump_json().encode())
        ts, ts_source = (m.ts, "device") if m.ts is not None else (now, "server")
        if ts > now + MAX_FUTURE_MS or ts < now - MAX_AGE_MS:
            return self.reject(topic, "timestamp ngoài khoảng cho phép", m.model_dump_json().encode())

        zone = self.zone(node["zone_id"])
        live = not m.buffered and ts > zone.last_live_ts and now - ts < self.s.offline_s * 1000
        values = {k: getattr(m, k) for k in RANGES}
        if live:
            quality, stuck = self.node(node["id"]).quality.classify(values, m.warmup)
        else:
            quality = {k: "good" if RANGES[k][0] <= v <= RANGES[k][1] else "bad"
                       for k, v in values.items() if v is not None}
            stuck = []
        cursor = self.db.insert("telemetry", dict(
            node_id=node["id"], ts=ts, zone_id=node["zone_id"], boot_id=m.boot_id, seq=m.seq, received_at=now,
            ts_source=ts_source, **values, presence=None if m.presence is None else int(m.presence),
            quality=json.dumps(quality), buffered=int(m.buffered), sim=int(m.sim)), or_ignore=True)
        self.db.execute("UPDATE nodes SET kind=? WHERE id=?", ("simulated" if m.sim else "real", node["id"]))
        self.mark_seen(node["id"])
        if cursor.rowcount == 0:
            self.duplicates += 1
            return
        if m.presence and ts > (zone.last_presence or 0):
            zone.last_presence = ts
        if not live:                      # dữ liệu cũ chỉ vào lịch sử, không ghi đè Twin
            return self.evaluate()

        zone.last_live_ts = ts
        if m.presence is not None:
            zone.presence_at = now
        for metric in list(zone.values):  # đại lượng mà cảm biến ngừng gửi
            if metric not in quality:
                zone.values[metric] = (zone.values[metric][0], "missing", zone.values[metric][2])
        for metric, q in quality.items():
            zone.values[metric] = (values[metric], q, ts)
        self.check_sensor_faults(node, quality, stuck)
        if quality.get("co2_ppm") == "good":
            self.forecaster.add(ts, values["co2_ppm"])
            self.check_forecast(node["zone_id"])
        self.check_thresholds(node["zone_id"], ts)
        self.evaluate()

    def _on_state(self, node, m, retained):
        if not retained:
            self.mark_seen(node["id"])
            if m.boot_id and m.boot_id != node["boot_id"]:
                self.db.insert("node_events", dict(node_id=node["id"], ts=self.clock(), kind="boot"))
            self.db.execute("UPDATE nodes SET boot_id=COALESCE(?,boot_id), fw=COALESCE(?,fw), uptime_s=?, "
                            "reset_reason=COALESCE(?,reset_reason) WHERE id=?",
                            (m.boot_id, m.fw, m.uptime_s, m.reset_reason, node["id"]))
        self.update_reported(node["id"], m.light, m.fan, only_if_unknown=retained)
        self.evaluate()

    def _on_status(self, node, m, retained):
        if m.status == "offline":
            self.mark_offline(node["id"])
        elif not retained:                # "online" được broker giữ lại có thể đã cũ
            self.mark_seen(node["id"])
        self.evaluate()

    def _on_event(self, node, m, retained):
        if retained:
            return
        now = self.clock()
        if m.ts is not None and now - m.ts > self.s.offline_s * 1000:
            return                        # sự kiện xếp hàng quá cũ: không hành động theo nó
        self.mark_seen(node["id"])
        zone = self.zone(node["zone_id"])
        if m.type == "presence":
            zone.last_presence = max(zone.last_presence or 0, min(m.ts or now, now))
            zone.presence_at = now
        else:                             # nút bấm tại node: đảo đèn của zone
            light = self.db.one("SELECT * FROM actuators WHERE id=?", (f"{node['id']}:light",))
            if light:
                value = 0 if (light["reported"] or 0) > 0 else 100
                self.manual_command(light["id"], value, None, f"nút tại {node['id']}")
        self.evaluate()

    def _on_ack(self, node, m, retained):
        if retained:
            return
        self.mark_seen(node["id"])
        if self.commands.on_ack(node["id"], m) and m.result == "ok":
            self.update_reported(node["id"], m.light, m.fan)
        self.evaluate()

    def update_reported(self, node_id: str, light, fan, only_if_unknown: bool = False):
        now = self.clock()
        for type_, value in (("light", light), ("fan", fan)):
            actuator = f"{node_id}:{type_}"
            row = self.db.one("SELECT reported FROM actuators WHERE id=?", (actuator,))
            if value is None or not row or (only_if_unknown and row["reported"] is not None):
                continue
            self.db.execute("UPDATE actuators SET reported=?, reported_at=? WHERE id=?", (value, now, actuator))
            if row["reported"] is not None and row["reported"] != value:
                self.db.execute("UPDATE actuators SET last_change_at=? WHERE id=?", (now, actuator))

    def mark_seen(self, node_id: str):
        now = self.clock()
        node = self.db.one("SELECT status, zone_id FROM nodes WHERE id=?", (node_id,))
        self.db.execute("UPDATE nodes SET status='online', last_seen=? WHERE id=?", (now, node_id))
        if node["status"] != "online":
            self.db.insert("node_events", dict(node_id=node_id, ts=now, kind="online"))
            self.alerts.close("offline", zone=node["zone_id"], node=node_id)
            self.publish_config(node_id)

    def mark_offline(self, node_id: str):
        node = self.db.one("SELECT status, zone_id FROM nodes WHERE id=?", (node_id,))
        if node["status"] == "offline":
            return
        self.db.execute("UPDATE nodes SET status='offline' WHERE id=?", (node_id,))
        self.db.insert("node_events", dict(node_id=node_id, ts=self.clock(), kind="offline"))
        self.db.execute("UPDATE commands SET status='expired' WHERE node_id=? AND status='pending'", (node_id,))
        self.alerts.open("offline", f"{node_id} mất kết nối", zone=node["zone_id"], node=node_id)
