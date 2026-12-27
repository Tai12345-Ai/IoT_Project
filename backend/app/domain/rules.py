"""Luật điều khiển thuần túy: BR-01 (occupancy), BR-03 (mode), BR-04 (ưu tiên)."""
from dataclasses import dataclass

FAN_HYSTERESIS_C = 1.0
FAN_HYSTERESIS_CO2 = 100.0
BRIGHT_ON = {"lux": 500.0, "light_pct": 70.0}
BRIGHT_OFF = {"lux": 400.0, "light_pct": 60.0}


@dataclass
class Policy:
    light_pct: int
    bright_light_pct: int
    fan_on_c: float | None
    fan_on_co2: float | None


@dataclass
class Demand:
    """Trạng thái trễ của một zone, giữ giữa các lần đánh giá."""
    bright: bool = False
    temp: bool = False
    co2: bool = False


@dataclass
class Decision:
    value: int | None      # None: giữ nguyên trạng thái thiết bị
    source: str            # override | paused | safety | policy | vacant
    reason: str


def occupancy(observed: bool, last_presence: int | None, now: int, hold_ms: int) -> bool | None:
    """BR-01. None = không đủ dữ liệu; mất dữ liệu không được coi là phòng trống."""
    if not observed:
        return None
    return last_presence is not None and now - last_presence < hold_ms


def hysteresis(active: bool, value: float | None, on_at: float | None, off_at: float | None) -> bool:
    if on_at is None:
        return False
    if value is None:
        return active
    if value >= on_at:
        return True
    if value <= off_at:
        return False
    return active


def natural_light(measured: float, own_percent: int, gain: float) -> float:
    """Trừ phần ánh sáng do đèn của chính zone tạo ra, tránh vòng phản hồi."""
    return max(0.0, measured - gain * own_percent / 100)


def update_demand(demand: Demand, policy: Policy, temp: float | None, co2: float | None,
                  light_metric: str | None, natural: float | None) -> Demand:
    if light_metric and natural is not None:
        demand.bright = hysteresis(demand.bright, natural, BRIGHT_ON[light_metric], BRIGHT_OFF[light_metric])
    elif light_metric is None:
        demand.bright = False
    temp_off = None if policy.fan_on_c is None else policy.fan_on_c - FAN_HYSTERESIS_C
    co2_off = None if policy.fan_on_co2 is None else policy.fan_on_co2 - FAN_HYSTERESIS_CO2
    demand.temp = hysteresis(demand.temp, temp, policy.fan_on_c, temp_off)
    demand.co2 = hysteresis(demand.co2, co2, policy.fan_on_co2, co2_off)
    return demand


def decide(actuator: str, *, mode: str, policy: Policy, demand: Demand, occupied: bool | None,
           override: int | None, paused: bool, temp_valid: bool,
           has_temp: bool = True, co2_valid: bool = True) -> Decision:
    """BR-04: override > tạm dừng / an toàn > chính sách mode > mặc định tắt."""
    if override is not None:
        return Decision(override, "override", "Lệnh thủ công của quản trị viên")
    if paused:
        return Decision(None, "paused", "Tự động đang tạm dừng")
    if mode == "empty":
        return Decision(0, "policy", "Chế độ Empty")
    if occupied is None:
        return Decision(None, "safety", "Chưa đủ dữ liệu hiện diện, giữ nguyên")
    if not occupied:
        return Decision(0, "vacant", "Khu vực không có người")
    if actuator == "light":
        if demand.bright:
            return Decision(policy.bright_light_pct, "policy", "Đủ ánh sáng tự nhiên")
        return Decision(policy.light_pct, "policy", f"Có người, chế độ {mode}")
    if policy.fan_on_c is None and policy.fan_on_co2 is None:
        return Decision(0, "policy", "Chế độ không dùng quạt")
    if demand.temp or demand.co2:
        causes = [name for name, on in (("nhiệt độ cao", demand.temp), ("CO2 cao", demand.co2)) if on]
        return Decision(1, "policy", "Bật vì " + " và ".join(causes))
    if temp_valid:
        return Decision(0, "policy", "Nhiệt độ và CO2 dưới ngưỡng")
    if has_temp:
        return Decision(None, "safety", "Cảm biến nhiệt lỗi, giữ trạng thái quạt")
    if not co2_valid:
        return Decision(None, "safety", "Chưa có số đo CO2, giữ trạng thái quạt")
    return Decision(0, "policy", "CO2 dưới ngưỡng (khu không có cảm biến nhiệt)")
