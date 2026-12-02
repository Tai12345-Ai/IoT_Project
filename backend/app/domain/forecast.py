"""BR-06: dự báo sớm CO2 bằng lọc trung vị 3 điểm và hồi quy tuyến tính trên cửa sổ trượt."""
from collections import deque
from dataclasses import dataclass


@dataclass
class Forecast:
    current: float
    slope_ppm_min: float
    minutes_to_threshold: float | None


def median3(values: list[float]) -> list[float]:
    if len(values) < 3:
        return list(values)
    middle = [sorted(values[i - 1:i + 2])[1] for i in range(1, len(values) - 1)]
    return [values[0], *middle, values[-1]]


def fit_line(xs: list[float], ys: list[float]) -> tuple[float, float]:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return slope, my - slope * mx


class Co2Forecaster:
    def __init__(self, window_s: int = 300, min_samples: int = 20):
        self.window_ms, self.min_samples = window_s * 1000, min_samples
        self.samples: deque[tuple[int, float]] = deque()

    def add(self, ts: int, ppm: float):
        if self.samples and ts <= self.samples[-1][0]:
            return
        self.samples.append((ts, ppm))
        while ts - self.samples[0][0] > self.window_ms:
            self.samples.popleft()

    def evaluate(self, threshold: float) -> Forecast | None:
        if len(self.samples) < self.min_samples:
            return None
        end = self.samples[-1][0]
        xs = [(t - end) / 60000 for t, _ in self.samples]      # phút, mốc 0 là mẫu mới nhất
        slope, current = fit_line(xs, median3([v for _, v in self.samples]))
        minutes = (threshold - current) / slope if slope > 0 and current < threshold else None
        return Forecast(current, slope, minutes)
