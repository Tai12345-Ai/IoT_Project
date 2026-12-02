"""Kịch bản sự cố trên stack Docker: restart server và mất broker.

Đo số mẫu bị mất theo seq của từng node. Chạy:  .venv/Scripts/python tests/scenarios.py restart|broker
"""
import subprocess
import sys
import time

from stack_check import ROOT, call

QUERY = """
import sqlite3
db = sqlite3.connect('/data/classtwin.db')
for node, boot, lo, hi, got, buffered in db.execute(
    'select node_id, boot_id, min(seq), max(seq), count(distinct seq), sum(buffered) from telemetry '
    'where ts >= ? group by node_id, boot_id', (SINCE,)):
    print(node, hi - lo + 1 - got, got, buffered)
"""


def compose(*args):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, capture_output=True)


def losses(since_ms: int):
    out = subprocess.run(["docker", "compose", "exec", "-T", "core", "python", "-c",
                          QUERY.replace("SINCE", str(since_ms))], cwd=ROOT, check=True, capture_output=True, text=True)
    return [line.split() for line in out.stdout.split("\n") if line]


def wait_healthy(limit_s=120) -> float:
    start = time.time()
    while time.time() - start < limit_s:
        try:
            if call("/health")["mqtt_connected"]:
                return time.time() - start
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("FAIL  hệ thống không phục hồi trong thời hạn")


def main(kind: str):
    service, down_s = ("core", 45) if kind == "restart" else ("mosquitto", 75)
    wait_healthy()
    since = int(time.time() * 1000)
    time.sleep(30)
    print(f"Dừng {service} trong {down_s} s")
    compose("stop", service)
    time.sleep(down_s)
    compose("start", service)
    recovered = wait_healthy()
    time.sleep(60)
    rows = losses(since)
    lost = sum(int(r[1]) for r in rows)
    for node, missing, got, buffered in rows:
        print(f"  {node}: mất {missing}, nhận {got}, gửi bù {buffered}")
    ok = bool(rows) and lost == 0 and recovered <= 120
    print(f"{'PASS' if ok else 'FAIL'}  {kind}: phục hồi {recovered:.0f} s, mất {lost} mẫu")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "restart")
