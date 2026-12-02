"""Truy vấn tổng hợp cho API."""
from .domain import co2model

METRICS = ("temp_c", "rh", "co2_ppm", "lux", "light_pct")


def aggregate(db, zone_id: str, start: int, end: int, interval_s: int) -> list[dict]:
    """Chỉ tính các mẫu có chất lượng good."""
    columns = ", ".join(
        f"ROUND(AVG(CASE WHEN json_extract(quality,'$.{m}')='good' THEN {m} END), 2) AS {m}" for m in METRICS)
    width = interval_s * 1000
    return db.all(f"SELECT (ts / ?) * ? AS ts, COUNT(*) AS samples, MAX(presence) AS presence, {columns} "
                  "FROM telemetry WHERE zone_id=? AND ts BETWEEN ? AND ? GROUP BY ts / ? ORDER BY 1",
                  (width, width, zone_id, start, end, width))


def energy_summary(db, start: int, price_vnd: float) -> dict:
    events = db.all("SELECT * FROM energy_events WHERE started_at>=? ORDER BY started_at DESC LIMIT 200", (start,))
    zones = db.all("SELECT zone_id, COUNT(*) AS events, ROUND(SUM(energy_wh), 2) AS energy_wh "
                   "FROM energy_events WHERE started_at>=? GROUP BY zone_id ORDER BY zone_id", (start,))
    total = round(sum(z["energy_wh"] for z in zones), 2)
    return {"total_wh": total, "cost_vnd": round(total / 1000 * price_vnd), "zones": zones, "events": events,
            "note": "Ước lượng theo công suất khai báo, không phải đo điện năng."}


_LONGEST_RUN = """
WITH s AS (SELECT ts, ts - LAG(ts) OVER (ORDER BY ts) AS gap FROM telemetry
           WHERE node_id=? AND ts BETWEEN ? AND ?),
     g AS (SELECT ts, SUM(CASE WHEN gap IS NULL OR gap > ? THEN 1 ELSE 0 END) OVER (ORDER BY ts) AS grp FROM s)
SELECT MAX(span) AS span FROM (SELECT MAX(ts) - MIN(ts) AS span FROM g GROUP BY grp)
"""


def reliability(core, start: int, end: int) -> dict:
    """Ba chỉ số của Ch5: tỷ lệ bản tin đến, thời gian chạy liên tục dài nhất, số lần can thiệp."""
    db, nodes = core.db, []
    for node in db.all("SELECT id, kind, status FROM nodes ORDER BY id"):
        span = (node["id"], start, end)
        boots = db.all("SELECT boot_id, COUNT(DISTINCT seq) AS got, MAX(seq) - MIN(seq) + 1 AS expected "
                       "FROM telemetry WHERE node_id=? AND ts BETWEEN ? AND ? GROUP BY boot_id", span)
        got, expected = sum(b["got"] for b in boots), sum(b["expected"] for b in boots)
        run = db.one(_LONGEST_RUN, (*span, core.s.offline_s * 1000))
        buffered = db.one("SELECT COUNT(*) n FROM telemetry WHERE node_id=? AND ts BETWEEN ? AND ? "
                          "AND buffered=1", span)["n"]
        offline = db.one("SELECT COUNT(*) n FROM node_events WHERE node_id=? AND ts BETWEEN ? AND ? "
                         "AND kind='offline'", span)["n"]
        nodes.append(dict(node=node["id"], kind=node["kind"], status=node["status"], received=got, expected=expected,
                          delivery_pct=round(100 * got / expected, 2) if expected else None,
                          buffered=buffered, boots=len(boots), offline_events=offline,
                          longest_run_s=(run["span"] or 0) // 1000))
    interventions = db.all("SELECT ts, actor, detail FROM audit_log WHERE action='manual.intervention' "
                           "AND ts BETWEEN ? AND ? ORDER BY ts DESC", (start, end))
    rejected = db.one("SELECT COUNT(*) n FROM ingest_rejects WHERE ts BETWEEN ? AND ?", (start, end))["n"]
    return {"from": start, "to": end, "nodes": nodes, "interventions": interventions, "rejected_messages": rejected,
            "duplicates_since_start": core.duplicates}


def _vacancy_ach(core, zone_id: str, outdoor: float) -> float | None:
    """Ước lượng thông gió từ đoạn vắng người gần nhất trong 48 giờ."""
    rows = core.db.all("SELECT ts, co2_ppm, presence FROM telemetry WHERE zone_id=? AND ts>? "
                       "AND json_extract(quality,'$.co2_ppm')='good' ORDER BY ts",
                       (zone_id, core.clock() - 48 * 3_600_000))
    segments = [[]]
    for row in rows:
        gap = segments[-1] and row["ts"] - segments[-1][-1][0] > 120_000
        if row["presence"] != 0 or gap:
            segments.append([])
        if row["presence"] == 0:
            segments[-1].append((row["ts"], row["co2_ppm"]))
    settle = core.s.t_hold_s * 1000               # bỏ đoạn đầu: PIR có thể bỏ sót người ngồi yên
    for segment in reversed(segments):
        tail = [p for p in segment if p[0] - segment[0][0] >= settle]
        ach = co2model.estimate_ach(tail, outdoor)
        if ach:
            return ach
    return None


def _room(core) -> dict:
    return core.db.one("SELECT * FROM rooms WHERE id=?", (core.s.room_id,))


def co2_state(core) -> dict:
    room, current = _room(core), core.room_co2()
    out = dict(co2_ppm=None, zone=None, volume_m3=room["volume_m3"], outdoor_co2_ppm=room["outdoor_co2_ppm"],
               ach_estimate=None, people_estimate=None, forecast=None)
    if not current:
        return out
    out["co2_ppm"], out["zone"] = current
    out["ach_estimate"] = ach = _vacancy_ach(core, current[1], room["outdoor_co2_ppm"])
    forecast = core.forecaster.evaluate(1000)
    if forecast:
        minutes = forecast.minutes_to_threshold
        out["forecast"] = dict(slope_ppm_min=round(forecast.slope_ppm_min, 1),
                               minutes_to_1000=None if minutes is None else round(minutes, 1))
        if ach:
            out["people_estimate"] = round(co2model.estimate_people(
                forecast.current, forecast.slope_ppm_min, room["volume_m3"], ach, room["outdoor_co2_ppm"]))
    return out


def what_if(core, people: float, minutes: int, ach: float, co2_start: float | None) -> dict:
    room, current = _room(core), core.room_co2()
    c0 = co2_start or (current[0] if current else room["outdoor_co2_ppm"])
    args = (c0, people, room["volume_m3"], ach, room["outdoor_co2_ppm"])
    return {"co2_start": c0, "series": co2model.simulate(*args, minutes),
            "minutes_to_1000": co2model.minutes_to(1000, *args),
            "minutes_to_1500": co2model.minutes_to(1500, *args),
            "note": "Mô hình phòng hòa trộn đều; kết quả là ước lượng."}
