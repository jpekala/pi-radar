"""Optional systemd user credentials. Only encrypted bytes go to disk."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


class StoreError(Exception):
    pass


class MigrationRequired(StoreError):
    """A legacy record cannot authorize a TLS connection."""


def state_dir():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "pi-radar"


def supported():
    """Do not call encrypt to probe support: it can create a system host key."""
    try:
        key = Path("/var/lib/systemd/credential.secret").lstat()
        if not stat.S_ISREG(key.st_mode) or key.st_uid or key.st_mode & 0o077:
            return False
        result = subprocess.run(["/usr/bin/systemd-creds", "--version"],
                                capture_output=True, check=True, timeout=3)
        return int(result.stdout.split()[1]) >= 256
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return False


def crypt(action, data, identity):
    if not supported():
        raise StoreError
    args = ["/usr/bin/systemd-creds", "--user", "--name=pi-radar-" + identity]
    if action == "encrypt":
        args.append("--with-key=host")
    try:
        result = subprocess.run(args + [action, "-", "-"], input=data, capture_output=True,
                                check=True, timeout=5, start_new_session=True,
                                env={"PATH": "/usr/bin:/bin", "SYSTEMD_ASK_PASSWORD_AGENT": "0"})
        if not 0 < len(result.stdout) <= 65536:
            raise StoreError
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        raise StoreError from None


class LoginStore:
    """Atomic journal. Only the active record can start a publisher at boot."""

    def __init__(self):
        self.root = state_dir()
        self.path = self.root / "mqtt-login"

    def read(self):
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return "empty", b""
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size > 65600):
            raise StoreError
        mode, _, blob = self.path.read_bytes().partition(b"\n")
        if mode not in (b"active", b"paused", b"rejected") or not blob:
            raise StoreError
        return mode.decode("ascii"), blob

    def sync(self):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def write(self, mode, blob):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = self.root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise StoreError
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as f:
            try:
                f.write(mode.encode("ascii") + b"\n" + blob)
                f.flush()
                os.fsync(f.fileno())
                os.replace(f.name, self.path)
                self.sync()
            finally:
                Path(f.name).unlink(missing_ok=True)

    def pause(self, mode="paused"):
        previous, blob = self.read()
        if previous == "active":
            self.write(mode, blob)

    def forget(self):
        # If interrupted after replacing the record, no active login can survive.
        try:
            self.path.lstat()
        except FileNotFoundError:
            return
        self.write("paused", b"removed")
        self.path.unlink()
        self.sync()

    def seal(self, profile, identity):
        return crypt("encrypt", json.dumps(profile).encode(), identity)

    def unseal(self, identity):
        _, blob = self.read()
        if not blob:
            raise StoreError
        profile = json.loads(crypt("decrypt", blob, identity))
        if isinstance(profile, dict) and set(profile) == {"url", "username", "password"}:
            raise MigrationRequired
        if (not isinstance(profile, dict)
                or set(profile) != {"url", "username", "password", "destination", "trust"}
                or not all(isinstance(v, str) and 0 < len(v.encode()) <= 1024
                           and "\x00" not in v for v in profile.values())):
            raise StoreError
        return profile
