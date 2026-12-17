"""Optional outbound MQTT transport for the radar publisher."""
from __future__ import annotations

import json
import re
import secrets
import socket
import ssl
import threading
import time

EXPIRE_AFTER = 15
ONLINE = "online"
OFFLINE = "offline"
_SHUTDOWN_SECONDS = 1.5
_BIRTH_ONLINE = b"online"
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}", flags=re.ASCII)


def _load_mqtt():
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise RuntimeError("Install the optional requirements-mqtt.txt first") from None
    return mqtt


def _topic_path(value):
    return (
        isinstance(value, str)
        and all(value.split("/"))
        and not any(char in value for char in ("+", "#", "\x00"))
        and not value.startswith("$")
    )


class BrokerContext(ssl.SSLContext):
    """Paho dials a pinned numeric IP. Verify the original identity on every handshake."""

    def wrap_socket(self, sock, **options):
        options["server_hostname"] = self.identity
        return super().wrap_socket(sock, **options)


def broker_context(identity, ca_pem):
    context = BrokerContext(ssl.PROTOCOL_TLS_CLIENT)
    context.identity = identity
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.hostname_checks_common_name = False
    if ca_pem is None:
        context.load_default_certs()
    else:
        context.load_verify_locations(cadata=ca_pem)
    return context


class MqttTransport:
    """Per-instance publishing with explicit transport selection. Construct once; do not restart after close.

    A lock serializes callbacks and sends: a birth or reconnect arriving during a
    send cannot lose its snapshot request. No payload is kept for a future send.
    After a birth/reconnect the runner must read a new source sample; the flag is
    a request to sample again, never an instruction to reuse a cached state.
    """

    def __init__(self, *, host, port, instance_id, discovery_prefix, birth_topic,
                 username, password, identity, ca_pem=None, live_dashboard=False, plaintext=False):
        if not _ID.fullmatch(instance_id):
            raise ValueError("Invalid MQTT instance ID")
        if not (_topic_path(discovery_prefix) and _topic_path(birth_topic)):
            raise ValueError("Invalid MQTT topic configuration")
        if not username or not password:
            raise ValueError("MQTT credentials are required")

        self._host = host
        self._port = port
        self._birth_topic = birth_topic
        self._lock = threading.RLock()
        self._started = False
        self._closed = False
        self._connected = False
        self.login_rejected = False
        self._needs_snapshot = False
        self._needs_discovery = False
        self._birth_pending = False
        self._generation = 0
        self._outstanding = []
        self._deadline = None
        self._next_discovery = 0
        self._failed = False

        base = f"pi-radar/v1/{instance_id}"
        device_id = f"pi_radar_{instance_id}"
        self._direction = f"{base}/direction"
        self._motion = f"{base}/motion"
        self._publisher = f"{base}/availability/publisher"
        self._sensors = f"{base}/availability/sensors"
        self._discovery = f"{discovery_prefix}/device/{device_id}/config"
        if birth_topic in {self._direction, self._motion, self._publisher, self._sensors, self._discovery}:
            raise ValueError("MQTT birth topic cannot match a publisher topic")
        self._config = json.dumps({
            "device": {
                "identifiers": [device_id],
                "name": f"pi-radar {instance_id}",
                "manufacturer": "pi-radar",
            },
            "origin": {"name": "pi-radar"},
            "components": {
                "motion": {
                    "platform": "binary_sensor",
                    "name": "Motion detected",
                    "unique_id": f"{device_id}_motion",
                    "device_class": "motion",
                    "state_topic": self._motion,
                    "payload_on": "ON",
                    "payload_off": "OFF",
                    "expire_after": EXPIRE_AFTER,
                    "availability_mode": "all",
                    "availability": [
                        {"topic": self._publisher},
                        {"topic": self._sensors},
                    ],
                },
            },
        }, separators=(",", ":"))
        if live_dashboard:
            discovery = json.loads(self._config)
            suffix = "" if instance_id == "radar" else "_" + instance_id.replace("-", "_")
            discovery["device"]["name"] = "Pi Radar" if not suffix else f"Pi Radar {instance_id}"
            discovery["components"]["motion"].update(name="Motion", default_entity_id=f"binary_sensor.pi_radar{suffix}_motion")
            for side in ("front", "rear"):
                field = "value_json." + side
                discovery["components"][side + "_motion"] = {
                    **discovery["components"]["motion"],
                    "name": side.capitalize() + " motion",
                    "unique_id": f"{device_id}_{side}_motion",
                    "default_entity_id": f"binary_sensor.pi_radar{suffix}_{side}_motion",
                    "state_topic": self._direction,
                    "value_template": "{{ " + field + " if " + field + " in ['ON','OFF'] else '' }}",
                    "availability": [
                        {"topic": self._publisher},
                        {"topic": self._direction, "value_template":
                         "{{ 'online' if " + field + " in ['ON','OFF'] else 'offline' }}"},
                    ],
                }
            self._config = json.dumps(discovery, separators=(",", ":"))

        mqtt = _load_mqtt()
        self._success = mqtt.MQTT_ERR_SUCCESS
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"pi-radar-{instance_id}",
            protocol=mqtt.MQTTv311,
            clean_session=True,
        )
        self._client.username_pw_set(username, password)
        if plaintext is True:
            if port != 1883 or ca_pem is not None:
                raise ValueError("Invalid unencrypted transport")
        elif plaintext is False:
            self._client.tls_set_context(broker_context(identity, ca_pem))
        else:
            raise ValueError("Invalid transport")
        self._client.reconnect_delay_set(min_delay=2 + secrets.randbelow(3), max_delay=60)
        # Only retained discovery and shutdown use QoS 1; neither contains
        # motion information. No live message is buffered by this transport.
        self._client.max_queued_messages_set(8)
        self._client.will_set(self._publisher, OFFLINE, qos=1, retain=False)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    @property
    def connected(self):
        with self._lock:
            return self._connected and not self._closed

    @property
    def needs_snapshot(self):
        with self._lock:
            return (self._needs_snapshot or self._needs_discovery) and not self._closed

    @property
    def generation(self):
        with self._lock:
            return self._generation

    def start(self):
        with self._lock:
            if self._closed:
                raise RuntimeError("MQTT transport is closed")
            if self._started:
                return
            self._client.connect_async(self._host, self._port, keepalive=10)
            if self._client.loop_start() != self._success:
                raise RuntimeError("Failed to start MQTT worker")
            self._started = True

    def _publish(self, topic, payload, *, qos=0, retain=False):
        return self._client.publish(topic, payload, qos=qos, retain=retain)

    def _complete(self):
        try:
            if not all(info.is_published() for info in self._outstanding):
                return False
        except (ValueError, RuntimeError):
            self._failed = True
            return False
        self._outstanding.clear()
        self._deadline = None
        return True

    @property
    def stalled(self):
        with self._lock:
            return self._failed or (not self._complete() and
                                    time.monotonic() >= self._deadline)

    def _queue(self, topic, value, **options):
        info = self._publish(topic, value, **options)
        if info.rc != self._success:
            self._failed = True
            return False
        if not self._outstanding:
            self._deadline = time.monotonic() + 6
        self._outstanding.append(info)
        return True

    def _request_discovery(self):
        self._needs_discovery = True
        self._needs_snapshot = True

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        with self._lock:
            if self._closed:
                return
            self._connected = reason_code == 0
            self.login_rejected = getattr(reason_code, "value", reason_code) in (4, 5, 134, 135)
            if not self._connected:
                return
            self._generation += 1
            self._birth_pending = False
            self._next_discovery = 0
            self._request_discovery()
            if client.subscribe(self._birth_topic, qos=0)[0] != self._success:
                self._failed = True

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        with self._lock:
            self._connected = False
            self._generation += 1
            self._needs_snapshot = False

    def _on_message(self, client, userdata, message):
        if message.topic != self._birth_topic or message.payload != _BIRTH_ONLINE or message.retain:
            return
        with self._lock:
            if self._closed or not self._connected:
                return
            if not self._birth_pending:
                self._generation += 1
                self._birth_pending = True
            self._request_discovery()

    def send(self, state, *, generation, directions=None):
        """Try to publish a newly sampled ON/OFF/None; return local acceptance."""
        if state not in (None, "ON", "OFF"):
            raise ValueError("Motion state must be ON, OFF, or None")
        with self._lock:
            if self._closed or not self._connected or generation != self._generation:
                return False
            self._needs_snapshot = True
            if self._failed or not self._complete():
                return False
            if self._needs_discovery:
                now = time.monotonic()
                if now < self._next_discovery:
                    return False
                self._next_discovery = now + 5
                if not (self._queue(self._publisher, OFFLINE)
                        and self._queue(self._sensors, OFFLINE)
                        and self._queue(self._discovery, self._config, qos=1, retain=True)):
                    return False
                self._needs_discovery = False
                self._birth_pending = False
                # Wait for confirmed discovery and request a new sample.
                if not self._complete():
                    return False
            if directions is not None:
                if (set(directions) != {"front", "rear"}
                        or any(v not in ("ON", "OFF", "unavailable", "disabled") for v in directions.values())):
                    raise ValueError("Invalid direction states")
                if not self._queue(self._direction, json.dumps(directions)):
                    return False
            if state is not None and not self._queue(self._motion, state):
                return False
            sensors = ONLINE if state is not None else OFFLINE
            if not (self._queue(self._sensors, sensors) and self._queue(self._publisher, ONLINE)):
                return False
            self._needs_snapshot = False
            return True

    def close(self):
        """Bound the caller's wait; on lost ack use the Will and HA expiry."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            was_connected = self._connected
            self._connected = False
            if not self._started:
                return

        def shutdown():
            acknowledged = False
            try:
                if was_connected:
                    info = self._publish(self._publisher, OFFLINE, qos=1)
                    if info.rc == self._success:
                        info.wait_for_publish(timeout=0.6)
                        acknowledged = info.is_published()
            except (RuntimeError, ValueError, OSError):
                pass
            try:
                if not acknowledged:
                    sock = self._client.socket()
                    if sock is not None:
                        # Don't suppress the broker's Will with a clean
                        # DISCONNECT when the offline publish did not land.
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        sock.close()
                self._client.disconnect()
            finally:
                self._client.loop_stop()

        worker = threading.Thread(target=shutdown, daemon=True, name="pi-radar-mqtt-close")
        worker.start()
        worker.join(timeout=_SHUTDOWN_SECONDS)
        return not worker.is_alive()
