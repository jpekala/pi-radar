"""Network-free tests for the optional publisher."""
import json
import ssl
import os
import tempfile
from mqtt_publisher import endpoint, installation_id
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import mqtt_transport as transport

class FakeClient:
    def __init__(self, **kwargs):
        self.options = kwargs
        self.published = []
        self.subscribed = []
        self.shutdown = []
        self.failure_topic = None

    def username_pw_set(self, *args):
        self.credentials = args

    def tls_set_context(self, context):
        self.tls = context

    def will_set(self, topic, payload, *, qos, retain):
        self.will = topic, payload, qos, retain

    def reconnect_delay_set(self, **kwargs):
        self.backoff = kwargs

    def max_queued_messages_set(self, value):
        self.limit = value

    def connect_async(self, *args, **kwargs):
        self.connect_args = args, kwargs

    def loop_start(self):
        return 0

    def subscribe(self, topic, qos=0):
        self.subscribed.append((topic, qos))
        return 0, 1

    def publish(self, topic, payload, *, qos, retain):
        if topic == self.failure_topic:
            return SimpleNamespace(rc=4)
        self.published.append((topic, payload, qos, retain))
        return SimpleNamespace(rc=0, wait_for_publish=lambda timeout: None,
                               is_published=lambda: True)

    def disconnect(self):
        self.shutdown.append("disconnect")

    def loop_stop(self):
        self.shutdown.append("stop")

    def socket(self):
        return None

class TransportTest(unittest.TestCase):
    def setUp(self):
        fake_mqtt = SimpleNamespace(
            Client=FakeClient,
            CallbackAPIVersion=SimpleNamespace(VERSION2=2),
            MQTTv311=4,
            MQTT_ERR_SUCCESS=0,
        )
        self.mock = patch.object(transport, "_load_mqtt", return_value=fake_mqtt)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.bridge = transport.MqttTransport(
            host="broker.example", port=8883, instance_id="dev-unit",
            discovery_prefix="ha-dev", birth_topic="ha-dev/status",
            username="example", password="test-only", identity="broker.example", live_dashboard=True,
        )
        self.bridge.start()
        self.addCleanup(self.bridge.close)
        self.client = self.bridge._client
        self.base = "pi-radar/v1/dev-unit"
        self.publisher = f"{self.base}/availability/publisher"
        self.sensors = f"{self.base}/availability/sensors"
        self.motion = f"{self.base}/motion"
        self.discovery = "ha-dev/device/pi_radar_dev-unit/config"

    def connect(self):
        self.client.on_connect(self.client, None, None, 0, None)

    def test_worker_coalesces_and_preserves_cooldown_request(self):
        self.connect()
        birth = SimpleNamespace(topic="ha-dev/status", payload=b"online", retain=False)
        with patch.object(transport.time, 'monotonic', return_value=100) as clock:
            self.assertTrue(self.bridge.send(None, generation=self.bridge.generation))
            count = len(self.client.published)
            self.client.on_message(self.client, None, birth)
            generation = self.bridge.generation
            self.client.on_message(self.client, None, birth)
            self.assertEqual(self.bridge.generation, generation)
            self.assertFalse(self.bridge.send("ON", generation=generation))
            self.assertEqual(len(self.client.published), count)
            clock.return_value = 105
            self.assertTrue(self.bridge.send("OFF", generation=generation))
            self.assertEqual(sum(row[3] for row in self.client.published), 2)
            self.assertNotIn((self.motion,"ON",0,False), self.client.published)

    def test_pending_batch_expires_and_does_not_cache_motion(self):
        self.connect()
        with patch.object(transport.time, 'monotonic', return_value=10) as clock:
            info = SimpleNamespace(rc=0, is_published=lambda: False)
            with patch.object(self.client, 'publish', return_value=info) as publish:
                self.assertFalse(self.bridge.send("ON", generation=self.bridge.generation))
                self.assertFalse(self.bridge.send("OFF", generation=self.bridge.generation))
                self.assertEqual(publish.call_count, 3)
                self.assertFalse(self.bridge.stalled)
                clock.return_value = 16
                self.assertTrue(self.bridge.stalled)
            info.is_published = lambda: True
            self.assertTrue(self.bridge.send("OFF", generation=self.bridge.generation))
            self.assertNotIn((self.motion,"ON",0,False), self.client.published)

    def test_clean_tls_session_and_offline_will(self):
        self.assertTrue(self.client.options["clean_session"])
        self.assertTrue(self.client.tls.check_hostname)
        self.assertEqual(self.client.tls.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(self.client.will, (self.publisher, "offline", 1, False))

    def test_discovery_is_the_only_retained_publish(self):
        self.connect()
        self.assertTrue(self.bridge.needs_snapshot)
        self.assertTrue(self.bridge.send("ON", generation=self.bridge.generation))
        self.assertFalse(self.bridge.needs_snapshot)
        retained = [p for p in self.client.published if p[3]]
        self.assertEqual(len(retained), 1)
        topic, data, qos, _ = retained[0]
        self.assertEqual((topic, qos), (self.discovery, 1))
        device = json.loads(data)
        entity = device["components"]["motion"]
        self.assertEqual(entity["availability_mode"], "all")
        self.assertEqual([item["topic"] for item in entity["availability"]],
                         [self.publisher, self.sensors])
        self.assertEqual(entity["expire_after"], 15)
        self.assertEqual(entity["state_topic"], self.motion)
        self.assertEqual(self.client.published[-3:], [
            (self.motion, "ON", 0, False),
            (self.sensors, "online", 0, False),
            (self.publisher, "online", 0, False),
        ])

    def test_direction_payload_and_discovery(self):
        self.connect()
        self.bridge.send(None, generation=self.bridge.generation)
        config = json.loads(next(data for topic, data, _, _ in self.client.published
                                 if topic == self.discovery))
        for side in ("front", "rear"):
            sensor = config["components"][side + "_motion"]
            self.assertEqual(sensor["state_topic"], self.base + "/direction")
            self.assertIn(side, sensor["value_template"])
        states = {"front": "ON", "rear": "unavailable"}
        self.assertTrue(self.bridge.send(None, directions=states, generation=self.bridge.generation))
        self.assertIn((self.base + "/direction", json.dumps(states), 0, False), self.client.published)
        self.assertIn((self.sensors, "offline", 0, False), self.client.published)

    def test_failed_state_does_not_publish_healthy(self):
        self.connect()
        self.client.failure_topic = self.motion
        self.assertFalse(self.bridge.send("OFF", generation=self.bridge.generation))
        self.assertTrue(self.bridge.needs_snapshot)
        self.assertNotIn((self.sensors, "online", 0, False), self.client.published)

    def test_no_motion_replay_on_disconnect_or_birth(self):
        self.assertFalse(self.bridge.send("ON", generation=self.bridge.generation))
        self.connect()
        self.bridge.send("OFF", generation=self.bridge.generation)
        self.client.on_disconnect(self.client, None, None, 0, None)
        self.assertFalse(self.bridge.send("ON", generation=self.bridge.generation))
        self.client.published.clear()
        self.connect()
        self.assertTrue(self.bridge.needs_snapshot)
        self.assertTrue(all(item[0] != self.motion for item in self.client.published))
        self.bridge.send(None, generation=self.bridge.generation)
        self.assertEqual(self.client.published[-2:], [
            (self.sensors, "offline", 0, False),
            (self.publisher, "online", 0, False),
        ])
        self.client.published.clear()
        self.client.on_message(self.client, None,
                               SimpleNamespace(topic="ha-dev/status", payload=b"online", retain=False))
        self.assertTrue(self.bridge.needs_snapshot)
        self.assertTrue(all(item[0] != self.motion for item in self.client.published))

    def test_retained_or_unrelated_birth_does_not_reset_live_state(self):
        self.connect()
        self.bridge.send("OFF", generation=self.bridge.generation)
        before = list(self.client.published)
        for topic, payload, retain in (
            ("ha-dev/status", b"online", True),
            ("ha-dev/status", b"offline", False),
            ("other/status", b"online", False),
        ):
            self.client.on_message(self.client, None,
                                   SimpleNamespace(topic=topic, payload=payload, retain=retain))
        self.assertEqual(self.client.published, before)
        self.assertFalse(self.bridge.needs_snapshot)

    def test_discards_a_sample_across_birth_and_quick_reconnect(self):
        self.connect()
        old = self.bridge.generation
        self.client.on_message(self.client, None,
                               SimpleNamespace(topic="ha-dev/status", payload=b"online", retain=False))
        self.assertFalse(self.bridge.send("ON", generation=old))
        after_birth = self.bridge.generation
        self.client.on_disconnect(self.client, None, None, 0, None)
        self.connect()
        self.assertFalse(self.bridge.send("OFF", generation=after_birth))
        self.assertFalse(any(row[0] == self.motion for row in self.client.published))
        self.assertTrue(self.bridge.send(None, generation=self.bridge.generation))

    def test_close_sends_nonretained_offline_and_stops(self):
        self.connect()
        self.bridge.close()
        self.assertIn((self.publisher, "offline", 1, False), self.client.published)
        self.assertEqual(self.client.shutdown, ["disconnect", "stop"])
        self.assertFalse(self.bridge.connected)
        self.assertFalse(self.bridge.send("OFF", generation=self.bridge.generation))

if __name__ == "__main__":
    unittest.main()


class PublisherTests(unittest.TestCase):
    def test_identity_is_stable_and_separate(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"XDG_STATE_HOME": directory}):
            first = installation_id()
            self.assertEqual(first, installation_id())
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"XDG_STATE_HOME": directory}):
            self.assertNotEqual(first, installation_id())

    def test_reject_nonlocal_and_embedded_login(self):
        for url in ("mqtt://localhost", "mqtts://203.0.113.5", "mqtts://user@localhost", "mqtts://localhost/path", "https://localhost"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                endpoint(url)
