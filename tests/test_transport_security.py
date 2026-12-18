import os
import secrets
import json
import ssl
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from mqtt_login import LoginStore, MigrationRequired, StoreError
from mqtt_publisher import Client, endpoint, validated, trust_source, take_choice, PLAIN, ModeMismatch
from mqtt_transport import broker_context


class TransportSecurity(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, XDG_STATE_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.profile = dict(url="mqtts://localhost", username=secrets.token_hex(8),
                            password=secrets.token_hex(20))
        service = patch("mqtt_publisher.supported", return_value=False)
        service.start()
        self.addCleanup(service.stop)

    def test_only_local_answers_and_verified_tls(self):
        with patch("socket.getaddrinfo", return_value=[
                (0, 0, 0, "", ("127.0.0.1", 8883)),
                (0, 0, 0, "", ("203.0.113.1", 8883))]):
            with self.assertRaises(ValueError):
                endpoint(self.profile["url"])
        self.assertEqual(endpoint("mqtts://127.0.0.1"), ("127.0.0.1", 8883))
        self.assertEqual(endpoint("mqtts://[::1]"), ("::1", 8883))
        context = broker_context("localhost", None)
        self.assertTrue(context.check_hostname)
        self.assertFalse(context.hostname_checks_common_name)
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_legacy_never_connects(self):
        store = LoginStore()
        store.write("active", secrets.token_bytes(32))
        old = dict(self.profile, url="mqtt://localhost:1883")
        client = Client("unused", store=store)
        with patch("mqtt_login.crypt", return_value=json.dumps(old).encode()), \
                patch("socket.getaddrinfo") as dns, patch.object(client, "_start") as start:
            client.restore()
            self.assertEqual(client.status, "migration_required")
            self.assertEqual(store.read()[0], "paused")
            with self.assertRaises(MigrationRequired):
                client.resume()
            with self.assertRaises(ValueError):
                client.connect(old)
            start.assert_not_called()
            dns.assert_not_called()

    def test_sealed_endpoint_and_ca_change(self):
        store = LoginStore()
        store.root.mkdir(parents=True, mode=0o700)
        ca = store.root / "mqtt-ca.pem"
        ca.write_text("synthetic bundle")
        profile = dict(self.profile, destination="127.0.0.1", trust=trust_source()[0])
        store.write("active", secrets.token_bytes(32))
        client = Client("unused", store=store)
        with patch("mqtt_login.crypt", return_value=json.dumps(profile).encode()), \
                patch("socket.getaddrinfo") as dns, patch.object(client, "_start") as start:
            client.restore()
            start.assert_called_once_with(profile, None)
            dns.assert_not_called()
            ca.unlink()
            with self.assertRaises(MigrationRequired):
                validated(profile)
            client.restore()
            self.assertEqual(client.status, "migration_required")
            self.assertEqual(store.read()[0], "paused")
            start.assert_called_once()

    def test_destination_rechecked(self):
        for destination in ("203.0.113.1", "127.0.0.2"):
            with self.assertRaises((ValueError, StoreError)):
                validated(dict(self.profile, url="mqtts://127.0.0.1",
                               destination=destination, trust="system"))

    def test_choice_requires_explicit_plain_consent(self):
        for request in ({}, {"port":1883}, {"port":1883,"acknowledge_plain":1},
                        {"port":8883,"acknowledge_plain":True},{"port":1884}):
            with self.assertRaises(ValueError):
                take_choice(request)
        self.assertEqual(take_choice(dict(port=1883, acknowledge_plain=True)),1883)
        self.assertEqual(take_choice(dict(port=8883)),8883)

    def test_invalid_change_does_not_stop_current_session(self):
        client = Client("unused")
        with patch.object(client,"disconnect") as stop, patch("socket.getaddrinfo") as dns:
            for url,plain in (("mqtts://localhost:1883",False),("mqtt://localhost:8883",True),
                              ("mqtt://localhost",False),("mqtts://localhost",True)):
                with self.assertRaises(ValueError):
                    client.connect(dict(self.profile,url=url),plain=plain)
            stop.assert_not_called()
            dns.assert_not_called()

    def test_plain_is_bound_to_explicit_profile(self):
        client = Client("unused")
        profile = dict(self.profile,url="mqtt://127.0.0.1:1883")
        with patch.object(client,"_start") as start, patch("mqtt_publisher.trust_source") as trust:
            client.connect(profile,plain=True)
            saved = start.call_args.args[0]
            self.assertEqual(saved["trust"],PLAIN)
            self.assertEqual(validated(saved),("127.0.0.1",1883,"127.0.0.1",None))
            trust.assert_not_called()
            for update in (dict(trust="system"),dict(url="mqtts://localhost:8883"),
                           dict(destination="203.0.113.1")):
                with self.assertRaises(ValueError):
                    validated(dict(saved,**update))
            with patch.object(client.store,"unseal",return_value=saved):
                with self.assertRaises(ValueError):
                    client.resume(8883)
                start.assert_called_once()

    def test_mismatched_resume_preserves_live_child_and_paused_record(self):
        for saved_port, active_port in ((1883, 8883), (8883, 1883)):
            with self.subTest(saved=saved_port):
                client = Client("unused")
                client.store.write("paused", secrets.token_bytes(32))
                old = client.store.read()
                child = client.child = Mock()
                child.poll.return_value = None
                client.transport_port = active_port
                client.status = "motion"
                saved = dict(self.profile, destination="127.0.0.1", trust="system")
                if saved_port == 1883:
                    saved.update(url="mqtt://localhost:1883", trust=PLAIN)
                with patch.object(client.store, "unseal", return_value=saved), \
                        patch.object(client, "_start") as start, \
                        patch.object(client.store, "write") as write, \
                        patch.object(client, "stop") as stop, self.assertRaises(ModeMismatch):
                    client.resume(active_port)
                stop.assert_not_called()
                write.assert_not_called()
                start.assert_not_called()
                child.terminate.assert_not_called()
                self.assertIs(client.child, child)
                self.assertEqual(client.store.read(), old)
                self.assertEqual((client.status, client.transport_port), ("motion", active_port))

    def test_invalid_destination_or_trust_preserves_publisher(self):
        client = Client("unused")
        with patch.object(client, "disconnect") as stop, patch.object(client, "_start") as start:
            with patch("socket.getaddrinfo", side_effect=OSError), self.assertRaises(OSError):
                client.connect(self.profile)
            with patch("mqtt_publisher.trust_source", return_value=("fixture", "invalid")), self.assertRaises(ssl.SSLError):
                client.connect(self.profile)
            stop.assert_not_called()
            start.assert_not_called()
