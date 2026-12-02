"""Dữ liệu khởi tạo: phòng, zone, node, chính sách mode (BR-03), ngưỡng (BR-05)."""
from .auth import hash_password
from .config import Settings
from .db import Database

ZONES = [  # id, tên, vai trò, vị trí, node, có quạt
    ("Z1", "Khu bảng", "front", 1, "node-z1", True),
    ("Z2", "Khu giữa", "middle", 2, "node-z2", False),
    ("Z3", "Khu cuối", "back", 3, "node-z3", True),
]

# Khớp với node giả lập. Node thật phải hiệu chuẩn lại (docs/hardware/mua-linh-kien.md).
SIM_LIGHT_GAIN_LUX = 300

# mode -> vai trò -> (đèn %, đèn % khi trời sáng, quạt bật từ °C, quạt bật từ ppm CO2)
_ALL = lambda p: {"front": p, "middle": p, "back": p}
POLICIES = {
    "lecture": _ALL((100, 50, 28, 1000)),
    "presentation": {"front": (20, 20, 28, 1000), "middle": (50, 50, 28, 1000), "back": (50, 50, 28, 1000)},
    "group": _ALL((100, 100, 27, 1000)),
    "empty": _ALL((0, 0, None, None)),
}

# metric -> warn_hi, crit_hi, warn_lo, crit_lo, hysteresis, confirm_samples, confirm_s
THRESHOLDS = {
    "co2_ppm": (1000, 1500, None, None, 50, 3, 0),
    "temp_c": (30, 33, 18, None, 0.5, 3, 0),
    "rh": (80, None, 30, None, 2, 3, 300),
    "lux": (None, None, 300, None, 30, 3, 0),
    "light_pct": (None, None, 30, None, 5, 3, 0),
}


def add_node(db: Database, node_id: str, zone_id: str, kind: str, has_fan: bool, now: int):
    db.insert("nodes", dict(id=node_id, zone_id=zone_id, kind=kind, created_at=now), or_ignore=True)
    for type_, watts in [("light", 80.0)] + ([("fan", 60.0)] if has_fan else []):
        db.insert("actuators", dict(id=f"{node_id}:{type_}", node_id=node_id, zone_id=zone_id,
                                    type=type_, rated_power_w=watts), or_ignore=True)


def add_thresholds(db: Database, zone_id: str):
    for metric, t in THRESHOLDS.items():
        db.insert("thresholds", dict(zone_id=zone_id, metric=metric, warn_hi=t[0], crit_hi=t[1], warn_lo=t[2],
                                     crit_lo=t[3], hysteresis=t[4], confirm_samples=t[5], confirm_s=t[6]),
                  or_ignore=True)


def seed(db: Database, settings: Settings, now: int):
    room = settings.room_id
    db.insert("rooms", dict(id=room, name=f"Phòng {room}", mode="lecture", mode_source="seed",
                            mode_changed_at=now, volume_m3=150.0), or_ignore=True)
    for zone_id, name, role, pos, node_id, has_fan in ZONES:
        db.insert("zones", dict(id=zone_id, room_id=room, name=name, role=role, position=pos,
                                light_gain_lux=SIM_LIGHT_GAIN_LUX), or_ignore=True)
        add_node(db, node_id, zone_id, "simulated", has_fan, now)
        add_thresholds(db, zone_id)
    for mode, roles in POLICIES.items():
        for role, p in roles.items():
            db.insert("mode_policies", dict(mode=mode, zone_role=role, light_pct=p[0], bright_light_pct=p[1],
                                            fan_on_c=p[2], fan_on_co2=p[3]), or_ignore=True)
    for username, password, role in (("admin", settings.admin_password, "admin"),
                                     ("viewer", settings.viewer_password, "viewer")):
        if password and not db.one("SELECT 1 FROM users WHERE username=?", (username,)):
            db.insert("users", dict(username=username, pw_hash=hash_password(password), role=role, created_at=now))
