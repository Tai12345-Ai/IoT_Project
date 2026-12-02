"""Phân tích: BR-05 ngưỡng, BR-06 dự báo CO2, BR-07 lãng phí, BR-09 lỗi cảm biến."""
from .domain.thresholds import ThresholdState, step

LABELS = {"co2_ppm": ("CO2", "ppm"), "temp_c": ("Nhiệt độ", "°C"), "rh": ("Độ ẩm", "%"),
          "lux": ("Ánh sáng", "lux"), "light_pct": ("Ánh sáng", "%")}
FORECAST_MIN_SLOPE = 5.0
FORECAST_HORIZON_MIN = 10.0
FORECAST_REPEAT_MS = 900_000


class AnalyticsMixin:
    def check_thresholds(self, zone_id: str, ts: int):
        zone = self.zone(zone_id)
        for t in self.db.all("SELECT * FROM thresholds WHERE zone_id=?", (zone_id,)):
            metric = t["metric"]
            value = zone.good(metric)
            if value is None or zone.values[metric][2] != ts:
                continue
            if metric in ("lux", "light_pct") and not self._lights_at_max(zone):
                zone.thresholds.pop(metric, None)
                self.alerts.close("threshold", zone=zone_id, metric=metric)
                continue
            state = zone.thresholds.setdefault(metric, ThresholdState())
            changed, level = step(state, value, t, ts)
            if level is None:
                self.alerts.close("threshold", zone=zone_id, metric=metric)
            elif changed:
                name, unit = LABELS[metric]
                word = "vượt" if level.endswith("hi") else "dưới"
                severity = "critical" if level.startswith("crit") else "warning"
                self.alerts.open("threshold", f"{name} khu {zone_id} {word} ngưỡng {t[level]:g} {unit}",
                                 severity, zone=zone_id, metric=metric, value=value)

    def _lights_at_max(self, zone) -> bool:
        """Cảnh báo thiếu sáng chỉ có nghĩa khi có người và đèn đã bật hết mức."""
        light = self.db.one("SELECT reported FROM actuators WHERE zone_id=? AND type='light'", (zone.id,))
        return bool(zone.occupied and light and (light["reported"] or 0) >= 100)

    def check_forecast(self, zone_id: str):
        limit = self.db.one("SELECT warn_hi FROM thresholds WHERE zone_id=? AND metric='co2_ppm'", (zone_id,))
        if not limit or limit["warn_hi"] is None:
            return
        self.forecast = result = self.forecaster.evaluate(limit["warn_hi"])
        if result is None:
            return
        rising = (result.slope_ppm_min >= FORECAST_MIN_SLOPE and result.minutes_to_threshold is not None
                  and result.minutes_to_threshold <= FORECAST_HORIZON_MIN)
        if rising and not self.alerts.find("co2_forecast", zone=zone_id):
            if self.clock() - self.forecast_raised_at >= FORECAST_REPEAT_MS:
                self.forecast_raised_at = self.clock()
                self.alerts.open("co2_forecast",
                                 f"CO2 dự kiến vượt {limit['warn_hi']:g} ppm sau khoảng "
                                 f"{result.minutes_to_threshold:.0f} phút (+{result.slope_ppm_min:.0f} ppm/phút)",
                                 zone=zone_id, value=round(result.current))
        elif result.current >= limit["warn_hi"] or result.slope_ppm_min < FORECAST_MIN_SLOPE / 2:
            self.alerts.close("co2_forecast", zone=zone_id)

    def check_sensor_faults(self, node: dict, quality: dict, stuck: list[str]):
        bad = sorted(m for m, q in quality.items() if q == "bad")
        for metric in ("temp_c", "rh", "co2_ppm", "lux", "light_pct"):
            stuck_here = (metric == "co2_ppm" and "co2_ppm" in stuck) or (metric == "temp_c" and "temp_rh" in stuck)
            if metric in bad or stuck_here:
                why = "ngoài dải đo" if metric in bad else "kẹt một giá trị"
                self.alerts.open("sensor_fault", f"{LABELS[metric][0]} của {node['id']} {why}",
                                 zone=node["zone_id"], node=node["id"], metric=metric)
            elif quality.get(metric) == "good":
                self.alerts.close("sensor_fault", zone=node["zone_id"], node=node["id"], metric=metric)

    def check_zone_mismatch(self):
        """Các zone cùng phòng lệch nhiệt hơn 4 °C trong 10 phút: nghi cảm biến."""
        temps = [z.good("temp_c") for z in self.zones.values() if z.presence_at]
        temps = [t for t in temps if t is not None]
        if len(temps) < 2 or max(temps) - min(temps) <= 4:
            self.temp_mismatch_since = None
            self.alerts.close("sensor_check")
            return
        self.temp_mismatch_since = self.temp_mismatch_since or self.clock()
        if self.clock() - self.temp_mismatch_since >= 600_000:
            self.alerts.open("sensor_check", f"Nhiệt độ giữa các khu lệch {max(temps) - min(temps):.1f} °C, "
                             "cần kiểm tra cảm biến")

    def check_waste(self, zone, actuator: dict):
        """BR-07: khu trống mà thiết bị còn bật quá T_grace. Điện năng = công suất x thời gian."""
        now = self.clock()
        open_event = self.db.one("SELECT * FROM energy_events WHERE actuator_id=? AND ended_at IS NULL",
                                 (actuator["id"],))
        wasting = zone.occupied is False and (actuator["reported"] or 0) > 0
        if not wasting:
            zone.waste_since.pop(actuator["id"], None)
            if open_event and zone.occupied is not None:
                self.db.execute("UPDATE energy_events SET ended_at=? WHERE id=?", (now, open_event["id"]))
                self.alerts.close("energy_waste", zone=zone.id, metric=actuator["type"])
            return
        since = zone.waste_since.setdefault(actuator["id"], max(now, zone.vacant_since or now))
        if now - since < self.s.t_grace_s * 1000:
            return
        share = actuator["reported"] / 100 if actuator["type"] == "light" else 1
        power = actuator["rated_power_w"] * share
        if not open_event:
            self.db.insert("energy_events", dict(zone_id=zone.id, actuator_id=actuator["id"], started_at=since,
                                                 rated_power_w=power, energy_wh=power * (now - since) / 3.6e6))
            name = "Đèn" if actuator["type"] == "light" else "Quạt"
            self.alerts.open("energy_waste", f"{name} khu {zone.id} còn bật khi không có người",
                             zone=zone.id, metric=actuator["type"])
        else:
            self.db.execute("UPDATE energy_events SET energy_wh=? WHERE id=?",
                            (open_event["rated_power_w"] * (now - open_event["started_at"]) / 3.6e6,
                             open_event["id"]))
