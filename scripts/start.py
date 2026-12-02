"""Một lệnh dựng toàn hệ thống: tạo .env với mật khẩu ngẫu nhiên (nếu chưa có) rồi docker compose up."""
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
NODES = ["node-z1", "node-z2", "node-z3"]


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.168.255.255", 1))        # UDP connect không gửi gói nào
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def create_env():
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    nodes = ",".join(f"{node}:{secrets.token_urlsafe(12)}" for node in NODES)
    values = {"EDGE_HOST_IP": lan_ip(), "MQTT_CORE_PASSWORD": secrets.token_urlsafe(18), "MQTT_NODES": nodes,
              "ADMIN_PASSWORD": secrets.token_urlsafe(9), "VIEWER_PASSWORD": secrets.token_urlsafe(9)}
    lines = []
    for line in template.splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={values[key]}" if key in values else line)
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Đã tạo .env. Mật khẩu admin/viewer nằm trong file này; không commit.")


if __name__ == "__main__":
    if not ENV.exists():
        create_env()
    code = subprocess.call(["docker", "compose", "up", "-d", "--build", *sys.argv[1:]], cwd=ROOT)
    if code == 0:
        print("Dashboard: http://localhost:8000")
    sys.exit(code)
