"""Single-process guard and local activation channel for Linux desktops."""
from __future__ import annotations

import fcntl
import time
from pathlib import Path


class SingleInstance:
    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.lock_path = state_dir / "cal.lock"
        self.activation_path = state_dir / "activate"
        self._lock = None
        self._last_activation = ""

    def acquire(self) -> bool:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._lock = self.lock_path.open("a+")
        try:
            fcntl.flock(self._lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._lock.close()
            self._lock = None
            return False
        self.activation_path.unlink(missing_ok=True)
        return True

    def activate_existing(self) -> bool:
        try:
            token = str(time.time_ns())
            self.activation_path.write_text(token, encoding="ascii")
            return True
        except OSError:
            return False

    def poll(self) -> bool:
        try:
            token = self.activation_path.read_text(encoding="ascii")
        except OSError:
            return False
        if not token or token == self._last_activation:
            return False
        self._last_activation = token
        return True

    def close(self) -> None:
        self.activation_path.unlink(missing_ok=True)
        if self._lock is not None:
            fcntl.flock(self._lock.fileno(), fcntl.LOCK_UN)
            self._lock.close()
            self._lock = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()
