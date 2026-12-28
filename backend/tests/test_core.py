"""Kịch bản mức hệ thống của Core (tương ứng các test case trong SRS)."""
from conftest import START


def test_presence_turns_light_on_and_ack_syncs(rig):
    rig.telemetry(lux=200.0)
    assert [c["value"] for c in rig.commands("node-z1") if c["actuator"] == "light"] == [100]
    rig.ack_all()
    light = rig.actuator("node-z1:light")
    assert (light["reported"], light["desired"]) == (100, 100)


def test_presentation_dims_front(rig):
    rig.run(20)
    rig.core.set_mode("presentation", "manual", "admin")
    rig.run(20)
    assert rig.actuator("node-z1:light")["reported"] == 20


def test_bright_room_halves_light(rig):
    rig.run(30, lux=800.0)
    assert rig.actuator("node-z1:light")["reported"] == 50


def test_fan_on_heat_and_co2(rig):
    rig.run(100, temp_c=30.0, rh=55.0)
    assert rig.actuator("node-z1:fan")["reported"] == 1
    rig.run(100, temp_c=25.0, rh=56.0, co2_ppm=1200.0)
    assert rig.actuator("node-z1:fan")["reported"] == 1
    rig.run(100, temp_c=25.0, rh=57.0, co2_ppm=600.0)
    assert rig.actuator("node-z1:fan")["reported"] == 0


def test_fan_follows_co2_when_zone_has_no_temp_sensor(rig):
    fan = lambda: rig.actuator("node-z1:fan")["reported"]
    rig.run(100, temp_c=None, rh=None, co2_ppm=1200.0)
    assert fan() == 1
    rig.run(100, temp_c=None, rh=None, co2_ppm=950.0)     # trong khoảng trễ 900-1000
    assert fan() == 1
    rig.run(100, temp_c=None, rh=None)                    # mất cả CO2: giữ nguyên
    assert fan() == 1
    rig.run(100, temp_c=None, rh=None, co2_ppm=800.0)
    assert fan() == 0


def test_fan_holds_when_temp_sensor_fails(rig):
    rig.run(100, temp_c=25.0, rh=55.0, co2_ppm=1200.0)
    rig.run(100, temp_c=None, rh=None, co2_ppm=600.0)
    fan = rig.actuator("node-z1:fan")
    assert fan["reported"] == 1 and fan["desired_reason"].startswith("Cảm biến nhiệt lỗi")


def test_vacancy_turns_off_then_room_goes_empty(rig):
    rig.run(30)
    rig.run(320, presence=False)
    assert rig.core.zone("Z1").occupied is False and rig.actuator("node-z1:light")["reported"] == 0
    for node in ("node-z2", "node-z3"):
        rig.telemetry(node, presence=False)
    rig.run(620, nodes=("node-z1", "node-z2", "node-z3"), presence=False)
    assert rig.db.one("SELECT mode FROM rooms")["mode"] == "empty"
    rig.run(10, presence=True)
    assert rig.db.one("SELECT mode FROM rooms")["mode"] == "empty" and rig.alerts("mode_suggestion")


def test_override_has_priority_and_expires(rig):
    rig.run(20)
    rig.core.manual_command("node-z1:light", 0, 5, "admin")
    rig.ack_all()
    rig.run(60)
    assert rig.actuator("node-z1:light")["reported"] == 0
    rig.run(300)
    assert rig.actuator("node-z1:light")["reported"] == 100


def test_override_in_empty_zone_logs_energy_waste(rig):
    rig.telemetry(presence=False)
    rig.core.manual_command("node-z1:light", 100, 30, "admin")
    rig.ack_all()
    rig.run(420, presence=False)
    assert rig.alerts("energy_waste")
    assert rig.db.one("SELECT energy_wh FROM energy_events")["energy_wh"] > 5


def test_command_retries_once_then_fails(rig):
    rig.telemetry()
    first = rig.commands("node-z1")[0]["cmd_id"]
    rig.advance(8)
    assert [c["cmd_id"] for c in rig.commands("node-z1")].count(first) == 2
    assert rig.core.commands.get(first)["status"] == "timeout" and rig.alerts("actuator_fault")


def test_silent_node_goes_offline_without_commands(rig):
    rig.run(20)
    sent = len(rig.commands())
    rig.advance(45)
    assert rig.db.one("SELECT status FROM nodes WHERE id='node-z1'")["status"] == "offline"
    assert rig.alerts("offline") and rig.core.zone("Z1").occupied is None and len(rig.commands()) == sent
    rig.telemetry()
    assert not rig.alerts("offline")


def test_lwt_marks_offline(rig):
    rig.telemetry()
    rig.send("node-z1", "status", {"status": "offline"})
    assert rig.alerts("offline")


def test_duplicates_and_buffered_data(rig):
    rig.telemetry()
    body = dict(boot_id="b1", seq=1, ts=START, temp_c=26.0, rh=60.0)
    rig.send("node-z1", "telemetry", body)
    assert rig.core.duplicates == 1
    rig.send("node-z1", "telemetry", {**body, "seq": 0, "ts": START - 600_000, "temp_c": 40.0, "buffered": True})
    assert rig.db.one("SELECT COUNT(*) n FROM telemetry")["n"] == 2
    assert rig.core.zone("Z1").values["temp_c"][0] != 40.0       # dữ liệu cũ không ghi đè Twin


def test_malformed_messages_are_rejected_not_fatal(rig):
    rig.send("node-z1", "telemetry", b"{not json")
    rig.send("node-z1", "telemetry", b"[1,2,3]")
    rig.send("node-z1", "telemetry", {"boot_id": "b", "seq": 1, "temp_c": "nóng"})
    rig.send("node-z1", "telemetry", {"boot_id": "b", "seq": 1, "ts": START + 10**9})
    rig.send("node-z9", "telemetry", {"boot_id": "b", "seq": 1})
    rig.core.handle_message("classtwin/v1/R101/node-z1/telemetry", b"\xff\xfe" * 2000)
    assert rig.db.one("SELECT COUNT(*) n FROM ingest_rejects")["n"] == 6
    rig.telemetry()
    assert rig.db.one("SELECT COUNT(*) n FROM telemetry")["n"] == 1


def test_threshold_and_sensor_fault_alerts(rig):
    rig.run(50, co2_ppm=1600.0)
    assert rig.alerts("threshold")[0]["severity"] == "critical"
    rig.run(10, co2_ppm=1600.0, temp_c=99.0)
    assert rig.alerts("sensor_fault")


def test_co2_forecast_alert(rig):
    for i in range(36):                          # 20 ppm/phút từ 700: cảnh báo quanh 800
        rig.now += 10_000
        rig.telemetry(co2_ppm=700 + i * 20 / 6)
        rig.ack_all()
    assert rig.alerts("co2_forecast") and not [a for a in rig.alerts("threshold") if a["metric"] == "co2_ppm"]


def test_config_is_retained_for_local_fallback(rig):
    rig.telemetry()
    topic, payload, qos, retain = next(m for m in rig.sent if m[0].endswith("node-z1/config"))
    assert retain and qos == 1 and payload["policy"]["light_pct"] == 100


def test_restart_restores_state(rig):
    rig.run(20)
    from app.core import Core
    reborn = Core(rig.db, rig.core.s, clock=lambda: rig.now)
    assert reborn.zone("Z1").last_presence is not None
    assert rig.db.one("SELECT status FROM nodes WHERE id='node-z1'")["status"] == "offline"


def test_clock_stepping_backwards_does_not_flood_commands(rig):
    """BUG-001: đồng hồ máy chủ bị chỉnh lùi làm Core gửi lặp lệnh và ghi độ trễ âm."""
    rig.telemetry()
    rig.ack_all()
    rig.core.manual_command("node-z1:light", 20, 5, "admin")
    rig.now -= 3300
    rig.ack_all()
    assert rig.db.one("SELECT MIN(latency_ms) m FROM commands")["m"] >= 0
    rig.core.clear_override("node-z1:light", "admin")
    sent = len(rig.commands("node-z1"))
    for _ in range(5):
        rig.core.evaluate()
    assert len(rig.commands("node-z1")) == sent


def test_queued_old_messages_do_not_drive_the_twin(rig):
    """Sau khi Core khởi động lại, broker giao bù dữ liệu cũ: chỉ lưu lịch sử, không điều khiển theo nó."""
    rig.send("node-z1", "telemetry", dict(boot_id="b1", seq=1, ts=rig.now - 120_000, temp_c=26.0, presence=True))
    assert rig.db.one("SELECT COUNT(*) n FROM telemetry")["n"] == 1
    assert "temp_c" not in rig.core.zone("Z1").values
    rig.send("node-z1", "event", dict(type="button", ts=rig.now - 120_000))
    assert rig.actuator("node-z1:light")["override_until"] is None


def test_own_light_does_not_cause_oscillation(rig):
    """BUG-004: vòng kín cảm biến sáng nhìn thấy đèn của chính zone (220 lux nền + 3 lux mỗi % đèn)."""
    for _ in range(12):
        light = rig.actuator("node-z1:light")["reported"] or 0
        rig.run(10, lux=220.0 + 3 * light)
    assert len([c for c in rig.commands("node-z1") if c["actuator"] == "light"]) == 1
