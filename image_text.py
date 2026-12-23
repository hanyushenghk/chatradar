"""Apple Vision offline OCR. Compile once per process, pass bytes only over stdin."""
import atexit
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "native" / "ImageText.swift"
CACHE = ROOT / ".local" / "ocr"
NAME = "Apple Vision · 离线"
FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".tiff": "tiff",
           ".tif": "tiff", ".heif": "heif", ".heic": "heif", ".webp": "webp"}
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 20
UNAVAILABLE = "本机图片识别未就绪，请检查系统权限和命令行工具。"
ERRORS = {2: "图片损坏、格式不符或含多帧，请换用单张图片。",
          3: "图片超过 2400 万像素或单边超过 12000 像素，请缩小后再试。",
          4: "未识别出清晰的图片文字。", 5: "本机图片识别失败，请稍后重试。",
          6: "图片文字过多，请分成多张图片。"}

_lock = threading.Lock()
_busy = threading.Lock()
_build = None
_stamp = None
_retry_after = 0.0


def _trusted(path, directory=False):
    info = path.lstat()
    check = stat.S_ISDIR if directory else stat.S_ISREG
    if info.st_uid != os.getuid() or info.st_mode & 0o022 or not check(info.st_mode):
        raise ValueError(UNAVAILABLE)
    return info.st_ino, info.st_size, info.st_ctime_ns


def _worker():
    global _stamp, _build, _retry_after
    with _lock:
        if time.monotonic() < _retry_after:
            raise ValueError(UNAVAILABLE)
        build = None
        try:
            for path in (CACHE.parent, CACHE, CACHE / "swift"):
                path.mkdir(mode=0o700, exist_ok=True)
                _trusted(path, directory=True)
            source = _trusted(SOURCE)
            if _build is not None:
                exe = Path(_build.name) / "ImageText"
                if _stamp == (source, _trusted(exe)):
                    return exe
            # A fresh private build directory avoids trusting an executable left
            # behind by a different process. Swift's SDK module cache is shared.
            build = tempfile.TemporaryDirectory(dir=CACHE)
            exe = Path(build.name) / "ImageText"
            subprocess.run(["/usr/bin/swiftc", "-module-cache-path", CACHE / "swift", SOURCE, "-o", exe],
                           timeout=75, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True)
            check = subprocess.run([exe, "status"], timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
            if check.stdout.strip() != b"ready":
                raise ValueError(UNAVAILABLE)
            _stamp = source, _trusted(exe)
            atexit.register(build.cleanup)
            _build = build
            return exe
        except (OSError, subprocess.SubprocessError, ValueError):
            _retry_after = time.monotonic() + 60
            raise ValueError(UNAVAILABLE) from None
        finally:
            if build is not None and _build is not build:
                build.cleanup()


def status():
    try:
        _worker()
    except ValueError:
        return dict(ready=False, provider=NAME, reason=UNAVAILABLE)
    return dict(ready=True, provider=NAME, reason="")


def recognize(raw: bytes, suffix: str, language: str = "auto") -> str:
    """Speech language choices never affect OCR. Always read Chinese and English."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("请选择非空且不超过 8 MiB 的图片。")
    kind = FORMATS.get(suffix.lower()) if isinstance(suffix, str) else None
    if not kind:
        raise ValueError("图片格式不支持。")
    exe = _worker()
    if not _busy.acquire(blocking=False):
        raise ValueError("正在识别另一张图片，请稍后重试。")
    try:
        result = subprocess.run([exe, kind], input=raw, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=TIMEOUT)
        if result.returncode:
            raise ValueError(ERRORS.get(result.returncode, ERRORS[5]))
        text = result.stdout.decode().strip()
        if not text or any(ord(c) < 32 and c != "\n" for c in text):
            raise ValueError(ERRORS[4])
        if len(text) > 12000:
            raise ValueError(ERRORS[6])
        return text
    except subprocess.TimeoutExpired:
        raise ValueError("图片识别超时，请缩小后再试。") from None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise ValueError(ERRORS[5]) from None
    finally:
        _busy.release()
