"""BR-05: cảnh báo ngưỡng có xác nhận nhiều mẫu và độ trễ."""
from dataclasses import dataclass


@dataclass
class ThresholdState:
    active: str | None = None      # None | warn_hi | crit_hi | warn_lo | crit_lo
    candidate: str | None = None
    count: int = 0
    since: int = 0


def level_of(value: float, t: dict, active: str | None) -> str | None:
    """Mức hiện tại; mức đang mở chỉ được thoát khi vượt qua dải trễ."""
    hys = t["hysteresis"] or 0

    def over(limit, name):
        return limit is not None and value > (limit - hys if active == name else limit)

    def under(limit, name):
        return limit is not None and value < (limit + hys if active == name else limit)

    if over(t["crit_hi"], "crit_hi"):
        return "crit_hi"
    if over(t["warn_hi"], "warn_hi") or (active == "crit_hi" and over(t["warn_hi"], "crit_hi")):
        return "warn_hi"
    if under(t["crit_lo"], "crit_lo"):
        return "crit_lo"
    if under(t["warn_lo"], "warn_lo") or (active == "crit_lo" and under(t["warn_lo"], "crit_lo")):
        return "warn_lo"
    return None


def step(state: ThresholdState, value: float, t: dict, ts: int) -> tuple[bool, str | None]:
    """Cập nhật theo một mẫu tốt. Trả về (mức có đổi không, mức đang hiệu lực)."""
    level = level_of(value, t, state.active)
    if level == state.active:
        state.candidate, state.count = None, 0
        return False, state.active
    if level is None:                      # trở về bình thường: đóng ngay, đã có độ trễ
        state.active, state.candidate, state.count = None, None, 0
        return True, None
    if level != state.candidate:
        state.candidate, state.count, state.since = level, 0, ts
    state.count += 1
    if state.count >= t["confirm_samples"] and ts - state.since >= t["confirm_s"] * 1000:
        state.active, state.candidate, state.count = level, None, 0
        return True, level
    return False, state.active
