"""Observe only complete, stable files in the authorized local directory."""

import os
import re
import stat

from .contracts import Invalid, stamp
from .imports import failure
from .storage import fingerprint, stable_read


def scan(files, observed, data):
    """Collect at most four receipts, including errors, and the next observations."""
    rows, items, current = [], [], {}
    folder = os.open(files, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        for name in sorted(os.listdir(folder)):
            if name.startswith(".") or not name.lower().endswith((".txt", ".zip")):
                continue
            if re.search(r"[\x00-\x1f\ud800-\udfff]", name):
                continue
            try:
                info = os.stat(name, dir_fd=folder, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    continue
                sig = current[name] = fingerprint(info)
                if (data["seen"].get(name) == sig or observed.get(name) != sig
                        or len(items) + len(rows) >= 4):
                    continue
                raw = stable_read(folder, name, sig)
                if raw is None:
                    continue
                archive = name.lower().endswith(".zip")
                items.append(dict(name=name, data=raw, audio=archive and data["prefs"]["watchAudio"],
                                  image=archive and data["prefs"]["watchImage"]))
                data["seen"][name] = sig
            except FileNotFoundError:
                continue
            except Invalid as exc:
                data["seen"][name] = sig
                rows.append(failure(name, str(exc)))
            except OSError:
                rows.append(failure(name, "文件不可读，请检查权限"))
    finally:
        os.close(folder)
    old = data["seen"]
    data["seen"] = {k: v for k, v in old.items() if k in current}
    return current, items, rows, old != data["seen"]


def record(data, rows, now):
    data["inbox"] = [dict(item, at=stamp(now)) for item in rows] + data["inbox"]
    del data["inbox"][30:]
