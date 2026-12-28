from app.domain import co2model
from app.domain.forecast import Co2Forecaster
from app.domain.quality import QualityTracker
from app.domain.rules import Demand, Policy, decide, hysteresis, natural_light, occupancy
from app.domain.thresholds import ThresholdState, step

LECTURE = Policy(100, 50, 28, 1000)


def test_occupancy_br01():
    assert occupancy(True, 1000, 1000 + 299_000, 300_000) is True
    assert occupancy(True, 1000, 1000 + 300_000, 300_000) is False
    assert occupancy(False, None, 5000, 300_000) is None      # mất dữ liệu không phải phòng trống


def test_fan_hysteresis():
    assert hysteresis(False, 28.0, 28, 27) is True
    assert hysteresis(True, 27.5, 28, 27) is True
    assert hysteresis(True, 27.0, 28, 27) is False
    assert hysteresis(True, None, 28, 27) is True


def test_override_beats_everything():
    d = decide("light", mode="empty", policy=LECTURE, demand=Demand(), occupied=False, override=70,
               paused=True, temp_valid=False)
    assert (d.value, d.source) == (70, "override")


def test_unknown_occupancy_holds():
    d = decide("light", mode="lecture", policy=LECTURE, demand=Demand(), occupied=None, override=None,
               paused=False, temp_valid=True)
    assert d.value is None and d.source == "safety"


def test_own_light_removed_from_reading():
    assert natural_light(600, 100, 400) == 200


def test_quality_ranges_and_jump():
    tracker = QualityTracker()
    assert tracker.classify({"temp_c": 85.0})[0]["temp_c"] == "bad"
    tracker.classify({"temp_c": 25.0})
    assert tracker.classify({"temp_c": 31.0})[0]["temp_c"] == "suspect"
    assert tracker.classify({"temp_c": 31.2})[0]["temp_c"] == "good"


def test_quality_stuck_after_30_identical():
    tracker = QualityTracker()
    results = [tracker.classify({"temp_c": 25.0, "rh": 60.0}) for _ in range(30)]
    assert results[28][1] == [] and results[29][1] == ["temp_rh"]
    assert results[29][0]["temp_c"] == "suspect"


def test_quality_stuck_window_is_time_based():
    tracker = QualityTracker(sample_s=2)
    results = [tracker.classify({"co2_ppm": 413.0}) for _ in range(300)]      # 10 phút, mẫu mỗi 2 s
    assert results[298][1] == [] and results[299][1] == ["co2_ppm"]


def test_threshold_needs_three_samples_and_hysteresis():
    t = dict(warn_hi=1000, crit_hi=1500, warn_lo=None, crit_lo=None, hysteresis=50, confirm_samples=3, confirm_s=0)
    state = ThresholdState()
    assert [step(state, 1100, t, i)[1] for i in range(3)] == [None, None, "warn_hi"]
    assert step(state, 980, t, 4)[1] == "warn_hi"
    assert step(state, 940, t, 5) == (True, None)


def test_forecast_br06_ramp_from_700():
    f = Co2Forecaster(300, 20)
    for i in range(31):                                   # 20 ppm/phút, mẫu mỗi 10 s
        f.add(i * 10_000, 700 + i * 20 / 6)
    result = f.evaluate(1000)
    assert round(result.slope_ppm_min) == 20 and 9 < result.minutes_to_threshold < 11


def test_co2_model_recovers_ventilation_and_people():
    samples = [(m * 60_000, co2model.predict(1400, 0, 150, 2.0, 420, m)) for m in range(30)]
    assert abs(co2model.estimate_ach(samples, 420) - 2.0) < 0.01
    slope = co2model.predict(800, 20, 150, 1.0, 420, 1) - 800
    assert 18 < co2model.estimate_people(800, slope, 150, 1.0, 420) < 22
