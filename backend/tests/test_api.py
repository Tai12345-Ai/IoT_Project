"""Kiểm thử tích hợp: mọi endpoint của API."""
import re

import pytest
from app.main import create_app
from conftest import START, make_settings
from fastapi.testclient import TestClient

API = "/api/v1"
called: set = set()


@pytest.fixture
def client():
    app = create_app(make_settings(web_dir="khong-co"), clock=lambda: START, tick_s=0)

    @app.middleware("http")
    async def record(request, call_next):
        response = await call_next(request)
        called.add((request.method, request.url.path))
        return response

    with TestClient(app) as c:
        c.core = app.state.core
        c.core.handle_message("classtwin/v1/R101/node-z1/telemetry",
                              b'{"v":1,"node":"node-z1","boot_id":"b","seq":1,"temp_c":26,"rh":60,'
                              b'"co2_ppm":700,"lux":200,"presence":true}')
        yield c


def login(client, user="admin"):
    r = client.post(f"{API}/auth/login", json={"username": user, "password": f"{user}-pass-123"})
    assert r.status_code == 200
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"


def test_auth_required_and_roles(client):
    assert client.get(f"{API}/rooms/R101/twin").status_code == 401
    login(client, "viewer")
    assert client.get(f"{API}/rooms/R101/twin").status_code == 200
    assert client.put(f"{API}/rooms/R101/mode", json={"mode": "group"}).status_code == 403
    assert client.get(f"{API}/auth/me").json()["role"] == "viewer"
    assert client.post(f"{API}/auth/logout").status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401


def test_login_rate_limit(client):
    codes = [client.post(f"{API}/auth/login", json={"username": "admin", "password": "sai"}).status_code
             for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_room_control(client):
    login(client)
    assert client.put(f"{API}/rooms/R101/mode", json={"mode": "group"}).json()["room"]["mode"] == "group"
    assert client.put(f"{API}/rooms/R101/mode", json={"mode": "x"}).status_code == 422
    r = client.post(f"{API}/actuators/node-z1:light/commands", json={"value": 40, "duration_min": 10})
    assert r.status_code == 202 and r.json()["status"] == "pending"
    cmd = r.json()["cmd_id"]
    assert client.get(f"{API}/commands/{cmd}").json()["value"] == 40
    assert client.get(f"{API}/commands").json()["items"]
    assert client.post(f"{API}/actuators/node-z1:light/commands", json={"value": 400}).status_code == 422
    assert client.post(f"{API}/actuators/node-z2:light/commands", json={"value": 1}).status_code == 409
    assert client.delete(f"{API}/actuators/node-z1:light/override").status_code == 204
    assert client.put(f"{API}/rooms/R101/automation", json={"minutes": 5}).json()["room"]["auto_paused_until"]


def test_alerts(client):
    login(client)
    client.core.alerts.open("threshold", "thử", zone="Z1", metric="co2_ppm")
    alert = client.get(f"{API}/alerts?status=active&zone=Z1").json()["items"][0]
    assert client.post(f"{API}/alerts/{alert['id']}/ack").status_code == 204
    assert client.post(f"{API}/alerts/{alert['id']}/ack").status_code == 409
    assert client.post(f"{API}/alerts/{alert['id']}/close").status_code == 204


def test_history_and_reports(client):
    login(client)
    span = f"from={START - 3_600_000}&to={START + 1000}"
    page = client.get(f"{API}/zones/Z1/telemetry?{span}&limit=1").json()
    assert page["items"][0]["co2_ppm"] == 700 and page["next_cursor"]
    assert client.get(f"{API}/zones/Z1/telemetry?{span}&cursor={page['next_cursor']}").json()["items"] == []
    assert client.get(f"{API}/zones/Z1/telemetry/aggregate?{span}").json()["items"][0]["co2_ppm"] == 700
    assert client.get(f"{API}/zones/Z1/telemetry?from=0&to={START}").status_code == 422
    assert client.get(f"{API}/energy/summary").json()["total_wh"] == 0
    assert client.get(f"{API}/metrics/reliability").json()["nodes"][0]["delivery_pct"] == 100
    assert client.post(f"{API}/metrics/interventions", json={"note": "khởi động lại"}).status_code == 201
    assert client.get(f"{API}/rooms/R101/co2-model").json()["co2_ppm"] == 700
    r = client.post(f"{API}/rooms/R101/co2-model/what-if", json={"people": 40, "minutes": 45, "ach": 1}).json()
    assert len(r["series"]) == 46 and r["minutes_to_1000"] > 0
    assert client.get(f"{API}/audit").json()["items"]
    assert client.get(f"{API}/ingest/rejects").status_code == 200
    assert client.get(f"{API}/health").json()["status"] == "ok"


def test_configuration(client):
    login(client)
    assert len(client.get(f"{API}/zones").json()["items"]) == 3
    assert client.get(f"{API}/zones/Z1/thresholds").json()["items"]
    body = [{"metric": "co2_ppm", "warn_hi": 900, "crit_hi": 1400}]
    assert client.put(f"{API}/zones/Z1/thresholds", json=body).status_code == 200
    bad = [{"metric": "co2_ppm", "warn_hi": 1500, "crit_hi": 900}]
    assert client.put(f"{API}/zones/Z1/thresholds", json=bad).status_code == 422
    assert client.get(f"{API}/policies").json()["items"]
    policy = [{"zone_role": "front", "light_pct": 30, "bright_light_pct": 20, "fan_on_c": 29}]
    assert client.put(f"{API}/policies/presentation", json=policy).status_code == 200
    assert client.put(f"{API}/rooms/R101", json={"volume_m3": 200, "outdoor_co2_ppm": 420}).status_code == 200
    cal = {"light_gain_lux": 120, "light_gain_pct": 10}
    assert client.put(f"{API}/zones/Z1/calibration", json=cal).status_code == 200
    new = {"id": "node-z4", "zone_id": "Z4", "zone_name": "Khu mới", "has_fan": True}
    assert client.post(f"{API}/nodes", json=new).status_code == 201
    assert client.post(f"{API}/nodes", json=new).status_code == 409
    assert len(client.get(f"{API}/nodes").json()["items"]) == 4
    assert client.get(f"{API}/rooms/R101/twin").json()["zones"][3]["id"] == "Z4"


def test_websocket_sends_twin(client):
    login(client)
    with client.websocket_connect("/ws") as socket:
        assert socket.receive_json()["type"] == "twin.update"


def test_zz_every_endpoint_was_called(client):
    documented = {(method.upper(), path) for path, ops in client.app.openapi()["paths"].items() for method in ops}
    missed = {(method, path) for method, path in documented
              if not any(m == method and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", path), p) for m, p in called)}
    assert missed == set()
