"""Optional local motion publisher. The parent passes credentials by pipe."""
import ipaddress
import json
import os
import re
import secrets
import tempfile
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from mqtt_state import DirectionalMotion
from mqtt_login import LoginStore, StoreError, state_dir, supported


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def snapshot(opener, url):
    try:
        with opener.open(url, timeout=0.7) as r:
            data = r.read(16385)
            if len(data) > 16384:
                return None
        return json.loads(data)
    except (ValueError, OSError, HTTPException, RecursionError):
        return None



OPENER = build_opener(ProxyHandler({}), NoRedirect())


def endpoint(url):
    address = urlsplit(url)
    if (address.scheme != "mqtt" or not address.hostname or address.username is not None
            or address.password is not None or address.query or address.fragment
            or address.path not in ("", "/") or any(c.isspace() for c in url)):
        raise ValueError("Use mqtt://hostname:port")
    port = address.port if address.port is not None else 1883
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    addresses = socket.getaddrinfo(address.hostname, port, type=socket.SOCK_STREAM)
    allowed = [ipaddress.ip_network(n) for n in (
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "fc00::/7", "::1/128"
    )]
    ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
    if not ips or any(not any(ip in network for network in allowed) for ip in ips):
        raise ValueError("Choose a broker on your local network")
    return str(ips[0]), port


def installation_id():
    """Keep one non-secret identifier across release folders and worker restarts."""
    directory = state_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "mqtt-id"
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as pending:
            pending.write(secrets.token_hex(7).encode("ascii"))
        try:
            os.link(pending.name, path)
        except FileExistsError:
            pass  # Another startup already published a complete identifier.
        finally:
            os.unlink(pending.name)
    value = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", value):
        raise ValueError("Invalid MQTT installation ID")
    return value


def worker(source):
    from mqtt_transport import MqttTransport
    try:
        import paho.mqtt.client
    except ImportError:
        print("missing_dependency", flush=True)
        return
    login = json.loads(sys.stdin.buffer.readline(65536))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        host, port = endpoint(login["url"])
    except (ValueError, OSError):
        print("bad_address", flush=True)
        return
    options = dict(host=host, port=port, username=login["username"], password=login["password"],
                           instance_id=installation_id(), discovery_prefix="homeassistant", birth_topic="homeassistant/status",
                           ca_file=None, use_tls=False, live_dashboard=True)
    bridge = MqttTransport(**options)
    previous = generation = last_value = None
    last_sent = 0
    try:
        bridge.start()
        started = time.monotonic()
        while not stop.is_set():
            now = time.monotonic()
            if bridge.stalled:
                print("broker_unavailable", flush=True)
                if not bridge.close() or stop.wait(3):
                    break
                bridge = MqttTransport(**options)
                previous = generation = last_value = None
                last_sent = 0
                bridge.start()
                started = time.monotonic()
                continue
            if bridge.connected:
                current = bridge.generation
                if generation != current:
                    state = DirectionalMotion()
                    generation, last_sent = current, 0
                value = state.update(snapshot(OPENER, source), now)
                accepted = True
                if value != last_value or now - last_sent >= 5 or bridge.needs_snapshot or not last_sent:
                    accepted = bridge.send(value[0], directions=value[1], generation=current)
                    if accepted:
                        last_value, last_sent = value, now
                labels = {None: "radar_unavailable", "ON": "motion", "OFF": "quiet"}
                status = labels[value[0]] if accepted else "connecting"
            else:
                generation = None
                status = "broker_unavailable" if now - started > 6 else "connecting"
                if bridge.login_rejected:
                    status = "login_rejected"
            if status != previous:
                print(status, flush=True)
                previous = status
            if status == "login_rejected":
                break
            stop.wait(.8)
    finally:
        bridge.close()


class Client:
    def __init__(self, source, *, store=None):
        self.store = store or LoginStore()
        self.available = supported()
        self.retry_after = 0
        self.source = source
        self.lock = threading.RLock()
        self.child = None
        self.status = "disconnected"

    def describe(self, admin):
        with self.lock:
            result = dict(status=self.status, admin=admin)
            if admin:
                try:
                    mode, _ = self.store.read()
                except (OSError, StoreError):
                    mode = "damaged"
                result.update(storage=self.available, saved=mode)
            return result

    def restore(self):
        with self.lock:
            try:
                mode, _ = self.store.read()
                if self.child is not None:
                    return
                if mode == "active":
                    self._start(self.store.unseal(installation_id()), None)
                elif mode == "rejected":
                    self.status = "login_rejected"
            except (StoreError, ValueError, OSError, RecursionError):
                self.status = "store_error"

    def resume(self):
        with self.lock:
            if time.monotonic() < self.retry_after:
                raise ValueError()
            self.disconnect()
            profile = self.store.unseal(installation_id())
            _, blob = self.store.read()
            self._start(profile, blob)

    def disconnect(self, forget=False):
        with self.lock:
            # Commit the restart decision before a slow or interrupted shutdown.
            # Hold the lock so a late worker event cannot re-enable the login.
            completed = False
            try:
                if forget:
                    self.store.forget()
                else:
                    self.store.pause()
                completed = True
            except (StoreError, OSError):
                raise StoreError from None
            finally:
                self.stop()
                if not completed:
                    self.status = "store_error"

    def stop(self):
        with self.lock:
            old, self.child = self.child, None
            if old and old.poll() is None:
                old.terminate()
                try:
                    old.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    old.kill()
                    old.wait()
            self.status = "disconnected"

    def connect(self, profile, remember=False):
        with self.lock:
            if time.monotonic() < self.retry_after:
                raise ValueError()
            self.disconnect()
            host, port = endpoint(profile["url"])
            # Pin the resolved local endpoint, including the port, inside the seal.
            literal = f"[{host}]" if ":" in host else host
            profile = dict(profile, url=f"mqtt://{literal}:{port}")
            blob = self.store.seal(profile, installation_id()) if remember else None
            self._start(profile, blob)

    def _start(self, profile, blob):
        with self.lock:
            p = subprocess.Popen([sys.executable, "-B", __file__, self.source],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.child, self.status = p, "connecting"
            try:
                p.stdin.write(json.dumps(profile, ensure_ascii=False).encode() + b"\n")
                p.stdin.close()
            except OSError:
                self.disconnect()
                raise

            threading.Thread(target=self.monitor, args=(p, blob), daemon=True).start()

    def monitor(self, process, pending):
        errors = {"missing_dependency", "bad_address", "login_rejected"}
        valid = errors | {"connecting", "broker_unavailable", "radar_unavailable", "motion", "quiet"}
        with process.stdout:
            for line in process.stdout:
                status = line.decode().strip()
                with self.lock:
                    if self.child is process and status in valid:
                        try:
                            if status == "login_rejected":
                                self.retry_after = time.monotonic() + 30
                                self.store.pause("rejected")
                            elif pending and status in {"motion", "quiet", "radar_unavailable"}:
                                self.store.write("active", pending)
                                pending = None
                        except (OSError, StoreError):
                            self.stop()
                            self.status = "store_error"
                            return
                        self.status = status
        process.wait()
        with self.lock:
            if self.child is process and self.status not in errors:
                self.status = "stopped"


def handle_login(handler, client):
    """Accept control requests only from the loopback admin listener."""
    from authority import authority as format_host
    authority = format_host("127.0.0.1", handler.server.server_port)
    if (not handler.server.admin or handler.headers.get("Host") != authority
            or handler.headers.get("Origin") != "http://" + authority):
        return handler.reply(403, {})
    if handler.headers.get_content_type() != "application/json":
        return handler.reply(415, {})
    try:
        handler.connection.settimeout(3)
        size = int(handler.headers.get("Content-Length", ""))
        if handler.headers.get("Transfer-Encoding") or not 1 <= size <= 8192:
            raise ValueError()
        data = json.loads(handler.rfile.read(size))
        if handler.path in ("/api/mqtt-disconnect", "/api/mqtt-forget", "/api/mqtt-resume"):
            if data != {}:
                raise ValueError()
            if handler.path == "/api/mqtt-resume":
                client.resume()
            else:
                client.disconnect(forget=handler.path == "/api/mqtt-forget")
        else:
            remember = data.pop("remember", False) if isinstance(data, dict) else False
            if type(remember) is not bool:
                raise ValueError()
            keys = {"url", "username", "password"}
            if not isinstance(data, dict) or set(data) != keys | {"history"}:
                raise ValueError()
            if data["history"] not in ("excluded", "allow"):
                raise ValueError()
            for key in keys:
                if (not isinstance(data[key], str) or not 1 <= len(data[key].encode()) <= 1024
                        or "\x00" in data[key]):
                    raise ValueError()
            client.connect({key: data[key] for key in keys}, remember)
        handler.reply(200, {"status": client.status})
    except StoreError:
        handler.reply(409, {"error": "storage"})
    except (ValueError, OSError, RecursionError):
        handler.reply(400, {"error": "Check the local broker URL and login fields."})


if __name__ == "__main__":
    source = urlsplit(sys.argv[1])
    if sys.argv[1] != f"http://127.0.0.1:{source.port}/api/dual":
        raise SystemExit("Expected the local radar snapshot endpoint")
    worker(sys.argv[1])
