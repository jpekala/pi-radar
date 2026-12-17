"""Regression tests use generated data and never access the host credential manager."""
import io
import json
import os
import secrets
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from mqtt_login import LoginStore, StoreError
from mqtt_publisher import Client, handle_login


class LoginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for context in (patch.dict(os.environ, XDG_STATE_HOME=tmp.name),
                        patch("mqtt_publisher.supported", return_value=False),
                        patch("mqtt_login.supported", return_value=False)):
            context.start()
            self.addCleanup(context.stop)
        self.store = LoginStore()
        self.client = Client("unused", store=self.store)
        self.profile = dict(username=secrets.token_hex(6), password=secrets.token_hex(),
                            url="mqtts://localhost:8883")
        self.blob = secrets.token_hex().encode()

    def test_default_never_writes_login(self):
        with patch.object(self.client, "_start") as start:
            self.client.connect(self.profile)
            self.assertIsNone(start.call_args.args[1])
        self.assertFalse(self.store.path.exists())

    def test_no_fallback(self):
        with patch.object(self.client, "_start") as start:
            with self.assertRaises(StoreError):
                self.client.connect(self.profile, remember=True)
            start.assert_not_called()
        self.assertFalse(self.store.path.exists())

    def test_failed_replace_pauses_and_preserves(self):
        self.store.write("active", self.blob)
        with self.assertRaises(StoreError):
            self.client.connect(self.profile, remember=True)
        self.assertEqual(self.store.read(), ("paused", self.blob))
        with patch.object(self.client, "_start") as start:
            self.client.restore()
            start.assert_not_called()

    def test_pending_requires_authenticated_connection(self):
        self.store.write("paused", self.blob)
        for line in ("connecting", "broker_unavailable", "login_rejected"):
            proc = self.client.child = Mock(stdout=io.BytesIO((line+"\n").encode()))
            self.client.monitor(proc, secrets.token_hex().encode())
            self.assertEqual(self.store.read(), ("paused", self.blob))
        self.assertGreater(self.client.retry_after, time.monotonic())
        self.client.child = None
        with self.assertRaises(ValueError):
            self.client.resume()

    def test_interrupted_forget(self):
        self.store.write("active", self.blob)
        unlink = type(self.store.path).unlink

        def interrupt(path, **kw):
            if path == self.store.path:
                raise PermissionError
            return unlink(path, **kw)
        with patch("pathlib.Path.unlink", interrupt), self.assertRaises(PermissionError):
            self.store.forget()
        self.assertEqual(self.store.read(), ("paused", b"removed"))
        self.store.forget()
        self.assertFalse(self.store.path.exists())

    def test_corrupt_or_unavailable_store(self):
        self.store.write("active", self.blob)
        for payload in (b"junk", b"active\n", b"active\ninvalid"):
            self.store.path.write_bytes(payload)
            self.client.restore()
            self.assertEqual(self.client.describe(False), dict(status="store_error", admin=False))
            self.assertIsNone(self.client.child)
        self.client.disconnect(forget=True)

    def test_origin_required_for_all_controls(self):
        for path in ("forget", "resume", "connect", "disconnect"):
            handler = Mock(path="/api/mqtt-"+path, headers={"Host": "127.0.0.1:7777",
                                                           "Origin": "https://example.org"})
            handler.server.server_port = 7777
            handle_login(handler, self.client)
            handler.reply.assert_called_once_with(403, {})

    def test_endpoint_pinned_and_not_exposed(self):
        with patch("mqtt_publisher.endpoint", return_value=("127.0.0.2", 8883)), \
                patch.object(self.store, "seal", return_value=self.blob) as seal, \
                patch.object(self.client, "_start"):
            self.client.connect(self.profile, remember=True)
            self.assertEqual(seal.call_args.args[0]["url"], self.profile["url"])
            self.assertEqual(seal.call_args.args[0]["destination"], "127.0.0.2")
        for admin in (True, False):
            status = json.dumps(self.client.describe(admin))
            self.assertFalse(any(value in status for value in self.profile.values()))

    def test_crash_during_worker_shutdown_cannot_restore_login(self):
        for action in ("disconnect", "forget", "replace", "resume"):
            with self.subTest(action=action):
                self.store.write("active", self.blob)
                child = self.client.child = Mock()
                child.poll.return_value = None
                child.wait.side_effect = InterruptedError()
                with self.assertRaises(InterruptedError):
                    if action == "replace":
                        self.client.connect(self.profile, remember=True)
                    elif action == "resume":
                        valid = dict(self.profile, destination="127.0.0.1", trust="system")
                        with patch.object(self.store, "unseal", return_value=valid):
                            self.client.resume()
                    else:
                        self.client.disconnect(forget=action == "forget")
                child.terminate.assert_called_once()
                recovered = Client("unused", store=self.store)
                with patch.object(recovered, "_start") as start, \
                        patch.object(self.store, "unseal", return_value=self.profile):
                    recovered.restore()
                    start.assert_not_called()
                expected = ("empty", b"") if action == "forget" else ("paused", self.blob)
                self.assertEqual(self.store.read(), expected)

    def test_storage_failure_still_stops_worker_and_reports_incomplete(self):
        for op in ("forget", "pause"):
            with self.subTest(op=op):
                child = self.client.child = Mock()
                child.poll.return_value = None
                with patch.object(self.store, op, side_effect=OSError), self.assertRaises(StoreError):
                    self.client.disconnect(forget=op == "forget")
                child.terminate.assert_called_once()
                child.wait.assert_called_once()
                self.assertIsNone(self.client.child)
                self.assertEqual(self.client.status, "store_error")
