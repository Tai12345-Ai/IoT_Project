"""Chạy các node ảo. Biến môi trường: MQTT_HOST, MQTT_PORT, ROOM_ID, MQTT_NODES, SIM_NODES, SIM_SCENARIO."""
import json
import os
import queue
import time

import paho.mqtt.client as mqtt
from node import Room, VirtualNode

ROOM_ID = os.getenv("ROOM_ID", "R101")


class Link:
    def __init__(self, node: VirtualNode, password: str, host: str, port: int):
        self.node, self.base = node, f"classtwin/v1/{ROOM_ID}/{node.id}/"
        self.inbox: queue.Queue = queue.Queue()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=node.id)
        self.client.username_pw_set(node.id, password)
        self.client.will_set(self.base + "status", json.dumps({"v": 1, "node": node.id, "status": "offline"}),
                             qos=1, retain=True)
        self.client.on_connect = self._connected
        self.client.on_message = lambda c, u, m: self.inbox.put((m.topic, m.payload))
        self.client.reconnect_delay_set(1, 30)
        self.client.connect_async(host, port, keepalive=10)
        self.client.loop_start()
        self.next_sample = 0.0

    def send(self, kind: str, body: dict, retain=False):
        self.client.publish(self.base + kind, json.dumps(body), qos=1, retain=retain)

    def _connected(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            print(self.node.id, "bị từ chối:", reason)
            return
        client.subscribe([(self.base + "cmd", 1), (self.base + "config", 1)])
        self.send("status", {"v": 1, "node": self.node.id, "status": "online"}, retain=True)
        self.send("state", self.node.state(), retain=True)

    def step(self):
        node = self.node
        while not self.inbox.empty():
            topic, payload = self.inbox.get()
            body = json.loads(payload)
            if topic.endswith("/config"):
                node.config.update(body)
            else:
                self.send("cmd/ack", node.apply(body))
                self.send("state", node.state(), retain=True)
        connected = self.client.is_connected()
        node.offline_since = None if connected else (node.offline_since or time.time())
        node.fallback()
        if connected:
            for _ in range(min(20, len(node.buffer))):        # đẩy dần dữ liệu đệm, giữ nguyên ts gốc
                self.send("telemetry", {**node.buffer.popleft(), "buffered": True})
        if time.time() >= self.next_sample:
            self.next_sample = time.time() + node.config["telemetry_s"]
            sample = node.sample()
            if connected:
                self.send("telemetry", sample)
                self.send("state", node.state(), retain=True)
            else:
                node.buffer.append(sample)


def main():
    host, port = os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883"))
    passwords = dict(e.split(":", 1) for e in os.getenv("MQTT_NODES", "").split(",") if ":" in e)
    wanted = [n for n in os.getenv("SIM_NODES", "").split(",") if n]
    if not wanted:
        print("SIM_NODES trống: không có node ảo.")
        while True:
            time.sleep(3600)
    room, scenario = Room(), os.getenv("SIM_SCENARIO", "cycle")
    links = [Link(VirtualNode(n, room, has_co2=n == "node-z1", has_fan=n != "node-z2", scenario=scenario,
                              offset=i * 120), passwords.get(n, ""), host, port) for i, n in enumerate(wanted)]
    print("Node ảo:", ", ".join(wanted))
    last = time.time()
    while True:
        elapsed, last = time.time() - last, time.time()
        for link in links:
            link.node.physics(elapsed)
        room.step(elapsed, sum(link.node.fan for link in links))
        for link in links:
            link.step()
        time.sleep(0.2)


if __name__ == "__main__":
    main()
