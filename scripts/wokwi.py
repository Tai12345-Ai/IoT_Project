"""Công cụ cho node mô phỏng trên Wokwi.

  python scripts/wokwi.py build    biên dịch firmware bằng Docker
  python scripts/wokwi.py bridge   chuyển tiếp bản tin node-z1 giữa broker công cộng và broker của nhóm
"""
import argparse
import re
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = ROOT / "firmware"
SECRETS = FIRMWARE / "include" / "secrets.h"
NODE = "node-z1"
UP = ("telemetry", "state", "event", "status", "cmd/ack")      # node -> server
DOWN = ("cmd", "config")                                        # server -> node
MAX_PAYLOAD = 2048


def ensure_secrets():
    """Tiền tố topic ngẫu nhiên để người khác trên broker công cộng khó đoán ra."""
    if SECRETS.exists():
        return
    SECRETS.write_text(
        "// Tạo bởi scripts/wokwi.py. Không commit.\n#pragma once\n"
        f'#define TOPIC_PREFIX "ct-{secrets.token_hex(8)}/"\n'
        '#define MQTT_HOST "broker.hivemq.com"\n#define MQTT_PORT 1883\n', encoding="utf-8")
    print("Đã tạo", SECRETS.relative_to(ROOT))


def define(name: str) -> str:
    match = re.search(rf'^#define {name} "?([^"\r\n]+)"?', SECRETS.read_text(encoding="utf-8"), re.M)
    if not match:
        sys.exit(f"Thiếu {name} trong {SECRETS}")
    return match.group(1)


def env() -> dict:
    path = ROOT / ".env"
    if not path.exists():
        sys.exit("Chưa có .env: chạy python scripts/start.py trước.")
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def build() -> int:
    ensure_secrets()
    image = "classtwin-firmware"
    return (subprocess.call(["docker", "build", "-t", image, "-f", str(FIRMWARE / "Dockerfile"), str(FIRMWARE)])
            or subprocess.call(["docker", "run", "--rm", "-v", f"{FIRMWARE}:/work",
                                "-v", "classtwin-platformio:/root/.platformio", image]))


def bridge(args) -> int:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        sys.exit("Thiếu paho-mqtt: chạy bằng .venv/Scripts/python scripts/wokwi.py bridge")
    ensure_secrets()
    config = env()
    if NODE in config.get("SIM_NODES", "").split(",") and not args.allow_conflict:
        sys.exit(f"{NODE} đang được node giả lập Python chạy. Sửa .env thành SIM_NODES=node-z2,node-z3 "
                 "rồi chạy lại python scripts/start.py.")
    passwords = dict(e.split(":", 1) for e in config.get("MQTT_NODES", "").split(",") if ":" in e)
    if NODE not in passwords:
        sys.exit(f"Không thấy mật khẩu {NODE} trong MQTT_NODES")
    prefix = define("TOPIC_PREFIX")
    host = args.broker or define("MQTT_HOST")
    port = args.port or int(define("MQTT_PORT"))
    base = f"classtwin/v1/{config.get('ROOM_ID') or 'R101'}/{NODE}/"

    def client(name):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{name}-{uuid.uuid4().hex[:8]}")
        c.reconnect_delay_set(1, 30)
        return c

    local, remote = client("wokwi-local"), client("wokwi-remote")
    # Phía nhóm dùng đúng tài khoản của node-z1: bản tin lạ không thể đi quá quyền của một node.
    local.username_pw_set(NODE, passwords[NODE])
    local.tls_set(ca_certs=str(ROOT / "infra" / "certs" / "ca.crt"))

    def on_connect(side, topics):
        def handler(c, userdata, flags, reason, properties):
            if reason.is_failure:
                print(f"[{side}] bị từ chối: {reason}", flush=True)
                return
            print(f"[{side}] đã kết nối", flush=True)
            c.subscribe([(t, 1) for t in topics])
        return handler

    def upward(c, userdata, message):
        # Bản tin retained trên broker công cộng có thể đã cũ, không chuyển như bản tin mới.
        if message.retain or len(message.payload) > MAX_PAYLOAD:
            return
        topic = message.topic.removeprefix(prefix)
        local.publish(topic, message.payload, qos=1)
        print("lên  ", topic.removeprefix(base), flush=True)

    def downward(c, userdata, message):
        kind = message.topic.removeprefix(base)
        remote.publish(prefix + message.topic, message.payload, qos=1, retain=kind == "config")
        print("xuống", kind, flush=True)

    local.on_connect = on_connect("server nhóm", [base + k for k in DOWN])
    remote.on_connect = on_connect(f"broker {host}", [prefix + base + k for k in UP])
    local.on_message, remote.on_message = downward, upward
    local.connect("localhost", 8883, keepalive=20)
    remote.connect_async(host, port, keepalive=20)
    remote.loop_start()
    print("Đang chuyển tiếp. Ctrl+C để dừng.", flush=True)
    try:
        local.loop_forever()
    except KeyboardInterrupt:
        pass
    finally:
        remote.loop_stop()
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build")
    run = commands.add_parser("bridge")
    run.add_argument("--broker", help="ghi đè broker trong secrets.h")
    run.add_argument("--port", type=int)
    run.add_argument("--allow-conflict", action="store_true", help="chạy dù node giả lập Python cùng tên đang bật")
    arguments = parser.parse_args()
    sys.exit(build() if arguments.command == "build" else bridge(arguments))
