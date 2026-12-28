"""Tạo firmware/include/secrets_node.h cho node-z1, node-z2 thật: Wi-Fi, địa chỉ broker, mật khẩu node và CA.

  python scripts/node.py                    dùng IP mạng hiện tại của máy này
  python scripts/node.py --host 192.168.137.1   khi máy này tự phát Wi-Fi (Mobile hotspot)

Chạy python scripts/start.py trước để có .env và infra/certs/ca.crt.
"""
import argparse
import getpass
import json
import sys

from start import ROOT, lan_ip
from wokwi import env

NODES = {"node-z1": "MQTT_PASSWORD_Z1", "node-z2": "MQTT_PASSWORD_Z2"}
SECRETS = ROOT / "firmware" / "include" / "secrets_node.h"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", help="IP của máy chạy server, nhìn từ mạng Wi-Fi của node")
    host = parser.parse_args().host or lan_ip()
    passwords = dict(e.split(":", 1) for e in env().get("MQTT_NODES", "").split(",") if ":" in e)
    for node in NODES:
        if node not in passwords:
            sys.exit(f"Không thấy mật khẩu {node} trong MQTT_NODES")
    ca = ROOT / "infra" / "certs" / "ca.crt"
    if not ca.exists():
        sys.exit("Chưa có infra/certs/ca.crt: chạy python scripts/start.py trước.")
    print("Địa chỉ broker:", host)
    values = {"WIFI_SSID": input("Tên Wi-Fi (2,4 GHz): "),
              "WIFI_PASSWORD": getpass.getpass("Mật khẩu Wi-Fi (gõ không hiện chữ): "),
              "MQTT_HOST": host, **{name: passwords[node] for node, name in NODES.items()},
              "MQTT_CA": ca.read_text(encoding="ascii")}
    lines = [f"#define {name} {json.dumps(value, ensure_ascii=False)}" for name, value in values.items()]
    SECRETS.write_text("// Tạo bởi scripts/node.py. Không commit.\n#pragma once\n" + "\n".join(lines) + "\n",
                       encoding="utf-8")
    print("Đã tạo", SECRETS.relative_to(ROOT))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    main()
