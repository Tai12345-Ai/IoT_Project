"""Hành vi một node ảo: cảm biến, áp lệnh + ACK, bộ đệm khi mất mạng, luật cục bộ.

Giống firmware thật về hợp đồng dữ liệu; mọi bản tin mang cờ sim=true.
"""
import random
import time
import uuid
from collections import deque

BUFFER_SIZE = 360
FALLBACK_AFTER_S = 60


def now_ms() -> int:
    return int(time.time() * 1000)


class Room:
    """Không khí chung của phòng: CO2 theo cân bằng khối."""

    def __init__(self, volume=150.0):
        self.volume, self.co2, self.people = volume, 450.0, {}

    def step(self, seconds: float, fans_on: int):
        ach = 1.0 + 2.5 * fans_on
        source = sum(self.people.values()) * 0.0052 * 3600 / self.volume * 1000      # ppm/h
        self.co2 += (source - ach * (self.co2 - 420)) * seconds / 3600


class VirtualNode:
    def __init__(self, node_id, room: Room, has_co2: bool, has_fan: bool, scenario: str, offset: int = 0):
        self.id, self.room, self.has_co2, self.has_fan = node_id, room, has_co2, has_fan
        self.scenario, self.offset = scenario, offset
        self.boot_id, self.seq, self.started = uuid.uuid4().hex[:8], 0, time.time()
        self.light, self.fan, self.temp = 0, 0, 26.0
        self.config = {"telemetry_s": 10, "t_hold_s": 300, "mode": "lecture", "policy": None}
        self.buffer: deque = deque(maxlen=BUFFER_SIZE)
        self.last_motion = 0.0
        self.offline_since = None

    def occupied_now(self) -> bool:
        if self.scenario != "cycle":
            return self.scenario == "occupied"
        return (time.time() - self.started + self.offset) % 1800 < 1200       # 20 phút có, 10 phút vắng

    def physics(self, seconds: float):
        present = self.occupied_now()
        self.room.people[self.id] = 8 if present else 0
        target = (31.0 if present else 25.0) - (4.0 if self.fan else 0.0)
        self.temp += (target - self.temp) * min(1.0, seconds / 900)

    def sample(self) -> dict:
        motion = self.occupied_now() and random.random() < 0.9
        if motion:
            self.last_motion = time.time()
        self.seq += 1
        data = {"v": 1, "node": self.id, "boot_id": self.boot_id, "seq": self.seq, "ts": now_ms(), "sim": True,
                "temp_c": round(self.temp + random.gauss(0, 0.08), 2),
                "rh": round(62 + random.gauss(0, 0.6), 2),
                "lux": round(220 + self.light * 3.0 + random.gauss(0, 6), 1),
                "presence": motion}
        if self.has_co2:
            data["co2_ppm"] = round(self.room.co2 + random.gauss(0, 6))
        return data

    def state(self) -> dict:
        data = {"v": 1, "node": self.id, "boot_id": self.boot_id, "uptime_s": int(time.time() - self.started),
                "reset_reason": "poweron", "fw": "sim-1.0", "light": self.light}
        if self.has_fan:
            data["fan"] = self.fan
        return data

    def apply(self, command: dict) -> dict:
        ack = {"v": 1, "node": self.id, "cmd_id": command.get("cmd_id", "")}
        actuator, value = command.get("actuator"), command.get("value")
        if command.get("expires_at", 0) < now_ms():
            return {**ack, "result": "expired"}
        if actuator == "light" and isinstance(value, int) and 0 <= value <= 100:
            self.light = value
        elif actuator == "fan" and self.has_fan and value in (0, 1):
            self.fan = value
        else:
            return {**ack, "result": "rejected"}
        return {**ack, "result": "ok", actuator: value}

    def fallback(self):
        """Mất kết nối quá 60 s: tự điều khiển theo chính sách đã nhận (REL-03)."""
        policy = self.config.get("policy")
        if not policy or not self.offline_since or time.time() - self.offline_since < FALLBACK_AFTER_S:
            return
        if time.time() - self.last_motion >= self.config["t_hold_s"]:
            self.light, self.fan = 0, 0
            return
        self.light = policy["light_pct"]
        if self.has_fan and policy.get("fan_on_c") is not None:
            if self.temp >= policy["fan_on_c"]:
                self.fan = 1
            elif self.temp <= policy["fan_on_c"] - 1:
                self.fan = 0
