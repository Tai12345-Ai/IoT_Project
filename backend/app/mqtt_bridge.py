"""Cầu nối paho-mqtt <-> event loop. Core chỉ chạy trên event loop."""
import asyncio
import json
import logging

import paho.mqtt.client as mqtt

from .config import Settings

log = logging.getLogger("classtwin.mqtt")


class MqttBridge:
    def __init__(self, settings: Settings, loop: asyncio.AbstractEventLoop):
        self.s, self.loop, self.core = settings, loop, None
        # Phiên lưu trữ: broker giữ bản tin QoS 1 trong lúc Core khởi động lại (REL-02, NFR-05).
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="classtwin-core", clean_session=False)
        if settings.mqtt_password:
            self.client.username_pw_set(settings.mqtt_user, settings.mqtt_password)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(1, 30)

    @property
    def connected(self) -> bool:
        return self.client.is_connected()

    def start(self, core):
        self.core = core
        self.client.connect_async(self.s.mqtt_host, self.s.mqtt_port, keepalive=20)
        self.client.loop_start()

    def stop(self):
        self.client.disconnect()
        self.client.loop_stop()

    def publish(self, topic: str, payload: dict, qos: int = 1, retain: bool = False):
        # Lệnh không được xếp hàng khi mất broker: gửi muộn là sai, Core sẽ tự gửi lại.
        if self.connected:
            self.client.publish(topic, json.dumps(payload), qos=qos, retain=retain)

    def _on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            log.error("MQTT từ chối kết nối: %s", reason)
            return
        base = f"classtwin/v1/{self.s.room_id}/+/"
        client.subscribe([(base + kind, 1) for kind in ("telemetry", "state", "event", "status", "cmd/ack")])
        self.loop.call_soon_threadsafe(self.core.publish_config)

    def _on_message(self, client, userdata, message):
        self.loop.call_soon_threadsafe(self._deliver, message.topic, message.payload, message.retain)

    def _deliver(self, topic, payload, retained):
        try:
            self.core.handle_message(topic, payload, retained)
        except Exception:                      # một bản tin lỗi không được làm chết dịch vụ
            log.exception("Lỗi xử lý %s", topic)
