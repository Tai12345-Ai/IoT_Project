"""Kiểm thử tích hợp trên stack Docker đang chạy: TLS, tài khoản, ACL, lệnh đầu-cuối, dữ liệu hỏng.

Chạy từ thư mục gốc:  .venv/Scripts/python tests/stack_check.py
"""
import json
import ssl
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(line.split("=", 1) for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
           if "=" in line and not line.startswith("#"))
NODES = dict(entry.split(":", 1) for entry in ENV["MQTT_NODES"].split(","))
API = "http://localhost:8000/api/v1"
results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def call(path, body=None, method=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(API + path, data, headers, method=method), timeout=10) as r:
        return json.loads(r.read() or "null")


def mqtt_client(user=None, password=None):
    """Kết nối TLS vào cổng 8883. Trả về (client, có kết nối được không)."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.tls_set(ca_certs=str(ROOT / "infra" / "certs" / "ca.crt"), tls_version=ssl.PROTOCOL_TLS_CLIENT)
    if user:
        client.username_pw_set(user, password)
    done, outcome = threading.Event(), []

    def on_connect(c, u, flags, reason, props):
        outcome.append(not reason.is_failure)
        done.set()

    client.on_connect = on_connect
    client.connect("localhost", 8883)
    client.loop_start()
    done.wait(5)
    return client, bool(outcome and outcome[0])


def listen(client, topic):
    inbox = []
    client.on_message = lambda c, u, m: inbox.append((m.topic, m.payload))
    client.subscribe(topic, qos=1)
    return inbox


def main():
    token = call("/auth/login", {"username": "admin", "password": ENV["ADMIN_PASSWORD"]})["token"]

    for label, user, password in (("ẩn danh", None, None), ("sai mật khẩu", "node-z1", "sai")):
        client, connected = mqtt_client(user, password)
        check(f"Broker từ chối kết nối {label}", not connected)
        client.loop_stop()

    spy, connected = mqtt_client("core", ENV["MQTT_CORE_PASSWORD"])
    check("TLS 8883 với chứng chỉ của CA nội bộ", connected)
    seen = listen(spy, "classtwin/#")
    node, _ = mqtt_client("node-z2", NODES["node-z2"])
    time.sleep(0.5)
    seen.clear()
    for target in ("node-z1/telemetry", "node-z2/cmd", "node-z2/config"):
        node.publish(f"classtwin/v1/R101/{target}", '{"acl_probe":1}', qos=1)
    time.sleep(1.5)
    leaked = [t for t, p in seen if b"acl_probe" in p]
    check("ACL: node không ghi được vào node khác, cmd, config", not leaked, str(leaked))
    other = listen(node, "classtwin/v1/R101/node-z1/#")
    time.sleep(1.5)
    check("ACL: node không đọc được dữ liệu node khác", not other, str(len(other)))

    before = call("/metrics/reliability?hours=1", token=token)["rejected_messages"]
    node.publish("classtwin/v1/R101/node-z2/telemetry", "{hỏng", qos=1).wait_for_publish(5)
    time.sleep(1)
    after = call("/metrics/reliability?hours=1", token=token)["rejected_messages"]
    check("Bản tin hỏng bị từ chối và ghi lại", after > before, f"{before} -> {after}")

    latencies = []
    for i in range(20):
        cmd = call("/actuators/node-z1:light/commands", {"value": 20 if i % 2 else 60, "duration_min": 1},
                   token=token)
        for _ in range(60):
            time.sleep(0.1)
            row = call(f"/commands/{cmd['cmd_id']}", token=token)
            if row["status"] != "pending":
                break
        if row["status"] == "ok":
            latencies.append(row["latency_ms"])
    call("/actuators/node-z1:light/override", method="DELETE", token=token)
    check("20 lệnh thủ công được ACK trong 3 s (NFR-02)", len(latencies) == 20 and max(latencies) <= 3000,
          f"{len(latencies)}/20, trễ lớn nhất {max(latencies, default=None)} ms")
    def probe(_):
        try:
            call("/rooms/R101/twin", token=token)
            call("/alerts?status=active", token=token)
            return True
        except OSError:
            return False

    with ThreadPoolExecutor(20) as pool:
        good = sum(pool.map(probe, range(300)))
    check("300 lượt đọc đồng thời (20 luồng) không lỗi", good == 300, f"{good}/300")
    check("Core đang kết nối broker", call("/health")["mqtt_connected"])
    for client in (spy, node):
        client.disconnect()
        client.loop_stop()
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
