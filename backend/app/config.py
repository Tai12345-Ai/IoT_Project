"""Cấu hình đọc từ biến môi trường. Giá trị mặc định theo SRS."""
import os
from dataclasses import dataclass, field


def _str(name: str, default: str):
    return field(default_factory=lambda: os.getenv(name) or default)


def _int(name: str, default: int):
    return field(default_factory=lambda: int(os.getenv(name) or default))


@dataclass
class Settings:
    db_path: str = _str("DB_PATH", "data/classtwin.db")
    web_dir: str = _str("WEB_DIR", "../web")
    room_id: str = _str("ROOM_ID", "R101")

    mqtt_enabled: int = _int("MQTT_ENABLED", 1)
    mqtt_host: str = _str("MQTT_HOST", "localhost")
    mqtt_port: int = _int("MQTT_PORT", 1883)
    mqtt_user: str = _str("MQTT_USER", "core")
    mqtt_password: str = _str("MQTT_CORE_PASSWORD", "")

    admin_password: str = _str("ADMIN_PASSWORD", "")
    viewer_password: str = _str("VIEWER_PASSWORD", "")
    session_ttl_s: int = _int("SESSION_TTL_S", 28800)

    telemetry_s: int = _int("TELEMETRY_S", 10)
    t_hold_s: int = _int("T_HOLD_S", 300)            # BR-01
    t_empty_s: int = _int("T_EMPTY_S", 600)          # BR-02
    t_grace_s: int = _int("T_GRACE_S", 300)          # BR-07
    offline_s: int = _int("OFFLINE_S", 30)           # BR-08 / NFR-06
    ack_timeout_s: int = _int("ACK_TIMEOUT_S", 3)
    cmd_ttl_s: int = _int("CMD_TTL_S", 10)
    override_default_min: int = _int("OVERRIDE_MIN", 30)
    fan_min_toggle_s: int = _int("FAN_MIN_TOGGLE_S", 60)
    forecast_window_s: int = _int("FORECAST_WINDOW_S", 300)
    forecast_min_samples: int = _int("FORECAST_MIN_SAMPLES", 20)
    retention_days: int = _int("RETENTION_DAYS", 90)
