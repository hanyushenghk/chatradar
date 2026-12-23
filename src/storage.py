"""Private snapshots and race-resistant reads in the opt-in inbox."""

import json
import os
from pathlib import Path
import stat
import tempfile

from .contracts import MAX_FILE, SPACES, Invalid, require
from .domain import fresh


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise OSError("数据目录必须是普通目录")


def write_json(path, value):
    # JSON is replaced only after the full new snapshot is safely written.
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".writing-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def fingerprint(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def stable_read(folder, name, expected):
    """Use an opened parent directory; a replaced link must never be followed."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or fingerprint(info) != expected:
            return None
        if info.st_size > MAX_FILE:
            raise Invalid("单个文件不能超过 8 MiB")
        raw = f.read(MAX_FILE + 1)
        if len(raw) != info.st_size or fingerprint(os.fstat(f.fileno())) != expected:
            return None
        return raw


class SnapshotRepository:
    """Return an isolated state for every read. The owning Store serializes writes."""

    def __init__(self, root):
        self.root = Path(root)
        self.files = self.root / "inbox"
        private_dir(self.root)
        private_dir(self.files)

    def _path(self, space):
        require(space in SPACES, "空间无效")
        path = self.root / (space + ".json")
        if path.is_symlink():
            raise OSError("无效的数据文件")
        return path

    def load(self, space, hook):
        path = self._path(space)
        try:
            with path.open(encoding="utf-8") as handle:
                data = json.load(handle)
                # V0.1 state has no receive consent. Reconfirm when the approved
                # business, number or group allowlist has changed between runs.
                data["prefs"].setdefault("watchAudio", False)
                data["prefs"].setdefault("watchImage", False)
                config = hook if space == "personal" else None
                data["prefs"]["receive"] = bool(config and data["prefs"].get("receive") is True
                                                and data.get("receiveScope") == config.scope)
                data["prefs"]["autoDigest"] = (data["prefs"]["schedule"] is True
                                                and data["prefs"].get("autoDigest") is True)
                return data
        except FileNotFoundError:
            return fresh(space)

    def save(self, space, state):
        write_json(self._path(space), state)
