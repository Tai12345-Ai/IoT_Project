"""BR-09: phân loại chất lượng mẫu đo: good / suspect / bad."""
from collections import deque

RANGES = {"temp_c": (0, 60), "rh": (0, 100), "co2_ppm": (300, 5000), "lux": (0, 65535), "light_pct": (0, 100)}
JUMPS = {"temp_c": 3.0, "co2_ppm": 500.0}


class QualityTracker:
    """Giữ lịch sử ngắn của một node để phát hiện nhảy bậc và kẹt giá trị."""

    def __init__(self, sample_s: int = 10):
        self.last: dict[str, float] = {}
        # Kẹt = không đổi suốt 5 phút (nhiệt/ẩm) hoặc 10 phút (CO2), bất kể chu kỳ gửi.
        self.history = {"temp_rh": deque(maxlen=max(2, 300 // sample_s)),
                        "co2_ppm": deque(maxlen=max(2, 600 // sample_s))}

    def classify(self, values: dict, warmup: bool = False) -> tuple[dict, list[str]]:
        """Trả về (chất lượng từng đại lượng, danh sách cảm biến bị kẹt)."""
        quality = {}
        for metric, (low, high) in RANGES.items():
            value = values.get(metric)
            if value is None:
                continue
            if not low <= value <= high:
                quality[metric] = "bad"
                continue
            previous = self.last.get(metric)
            jumped = metric in JUMPS and previous is not None and abs(value - previous) > JUMPS[metric]
            quality[metric] = "suspect" if jumped else "good"
            # Mẫu nhảy bậc vẫn thành mốc mới: nếu thay đổi là thật, mẫu kế tiếp sẽ là good.
            self.last[metric] = value
        if warmup and "co2_ppm" in quality:
            quality["co2_ppm"] = "suspect"

        stuck = []
        if "temp_c" in quality and "rh" in quality:
            self._stuck("temp_rh", (values["temp_c"], values["rh"]), ("temp_c", "rh"), quality, stuck)
        if "co2_ppm" in quality and not warmup:
            self._stuck("co2_ppm", values["co2_ppm"], ("co2_ppm",), quality, stuck)
        return quality, stuck

    def _stuck(self, key, sample, metrics, quality, stuck):
        history = self.history[key]
        history.append(sample)
        if len(history) == history.maxlen and len(set(history)) == 1:
            stuck.append(key)
            for metric in metrics:
                if quality[metric] == "good":
                    quality[metric] = "suspect"
