"""Mô hình cân bằng khối CO2 của phòng (một vùng hòa trộn đều):

    dC/dt = N*G/V - ach*(C - Cout)

N: số người; G: CO2 mỗi người thở ra (L/s); V: thể tích phòng (m3);
ach: số lần trao đổi không khí mỗi giờ; Cout: CO2 ngoài trời (ppm).
Mọi kết quả là ước lượng, không thay cho phép đo.
"""
import math

from .forecast import fit_line

G_LPS = 0.0052   # người ngồi học, xấp xỉ giá trị ASHRAE 0.005 L/s


def _source_ppm_per_h(people: float, volume_m3: float) -> float:
    return people * G_LPS * 3600 / volume_m3 * 1000          # 1 L CO2 trong 1 m3 = 1000 ppm


def predict(c0, people, volume_m3, ach, outdoor, minutes) -> float:
    hours = minutes / 60
    source = _source_ppm_per_h(people, volume_m3)
    if ach <= 1e-6:
        return c0 + source * hours
    steady = outdoor + source / ach
    return steady + (c0 - steady) * math.exp(-ach * hours)


def simulate(c0, people, volume_m3, ach, outdoor, minutes: int) -> list[tuple[int, float]]:
    return [(m, round(predict(c0, people, volume_m3, ach, outdoor, m), 1)) for m in range(minutes + 1)]


def minutes_to(threshold, c0, people, volume_m3, ach, outdoor, horizon: int = 240) -> int | None:
    return next((m for m in range(horizon + 1)
                 if predict(c0, people, volume_m3, ach, outdoor, m) >= threshold), None)


def estimate_ach(samples: list[tuple[int, float]], outdoor: float) -> float | None:
    """Ước lượng ach từ đoạn CO2 giảm khi phòng trống: ln(C - Cout) tuyến tính theo giờ."""
    points = [(t / 3_600_000, math.log(c - outdoor)) for t, c in samples if c - outdoor > 50]
    if len(points) < 10 or points[-1][0] - points[0][0] < 1 / 12:       # cần ít nhất 5 phút
        return None
    xs = [p[0] - points[0][0] for p in points]
    ys = [p[1] for p in points]
    slope, intercept = fit_line(xs, ys)
    mean = sum(ys) / len(ys)
    total = sum((y - mean) ** 2 for y in ys)
    residual = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    if not total or slope > -0.05 or 1 - residual / total < 0.8:
        return None
    return round(-slope, 3)


def estimate_people(current, slope_ppm_min, volume_m3, ach, outdoor) -> float:
    source = slope_ppm_min * 60 + ach * (current - outdoor)             # ppm/h
    return max(0.0, source / _source_ppm_per_h(1, volume_m3))
