"""Independent, per-start operator access. No browser-issued credentials."""
import os
import secrets
import stat
import tempfile

from mqtt_login import state_dir


class Access:
    def __init__(self):
        self._key = None
        try:
            root = state_dir()
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            info = root.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077):
                return
            key = secrets.token_hex(32)
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as out:
                try:
                    out.write(key.encode() + b"\n")
                    out.flush()
                    os.replace(out.name, root / "mqtt-admin")
                finally:
                    if os.path.exists(out.name):
                        os.unlink(out.name)
            self._key = "Bearer " + key
        except OSError:
            pass

    @property
    def enabled(self):
        return self._key is not None

    def allows(self, headers):
        values = headers.get_all("Authorization", [])
        return (self.enabled and len(values) == 1 and values[0].isascii()
                and secrets.compare_digest(self._key, values[0]))
