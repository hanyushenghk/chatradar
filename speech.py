"""Bounded offline transcription, with no provider fallback or network calls."""
from hashlib import sha256
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import threading


ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".local" / "speech"
MODEL = DATA / "ggml-small-q5_1.bin"
RUNTIME = DATA / "runtime"
WORKER = ROOT / "native" / "speech_worker.py"
MODEL_HASH = "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"
RUNTIME_HASH = "298c6ed082ddd5141799df6ef1d3c728e5974130ace913d978862e1b2bce4c3c"
NAME = "Whisper small · 离线"
SUFFIXES = frozenset((".opus", ".ogg", ".m4a", ".mp3", ".wav", ".aac", ".oga", ".caf", ".aiff", ".flac"))
LANGUAGES = frozenset("auto zh en es pt fr de ja ko ar hi ru it".split())
LIMIT = 180
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 55
_CACHE = None
_guard = threading.Lock()
_busy = threading.Lock()
_ERRORS = {2: "语音文件损坏或格式不支持。", 3: "语音超过 180 秒或解码后过大，请分段。",
           4: "没有识别出清晰语音。", 5: "本机语音识别未完成，请检查模型或稍后重试。"}


def _stamp(path):
    s = path.lstat()
    if (s.st_uid != os.getuid() or s.st_mode & 0o022 or
            not (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode))):
        raise ValueError
    return (str(path), s.st_ino, s.st_size, s.st_ctime_ns)


def _verify():
    global _CACHE
    with _guard:
        paths = [DATA.parent, DATA, MODEL, WORKER, RUNTIME]
        modules = sorted(p for p in RUNTIME.rglob("*") if p.suffix in {".py", ".pyc", ".so", ".dylib"} or p.is_symlink())
        stamp = [_stamp(p) for p in paths+modules]
        if stamp == _CACHE:
            return
        if MODEL.stat().st_size != 190085487:
            raise ValueError
        h = sha256()
        with MODEL.open("rb") as f:
            for data in iter(lambda: f.read(1024*1024), b""):
                h.update(data)
        if h.hexdigest() != MODEL_HASH:
            raise ValueError
        h = sha256()
        for p in modules:
            h.update(p.relative_to(RUNTIME).as_posix().encode() + b"\0" + sha256(p.read_bytes()).digest())
        if h.hexdigest() != RUNTIME_HASH:
            raise ValueError
        _CACHE = stamp


def status():
    try:
        _verify()
    except (OSError, ValueError, RuntimeError):
        return dict(ready=False, reason="本机语音组件未安装或校验失败，请检查安装。", provider=NAME)
    return dict(ready=True, reason="", provider=NAME)


def transcribe(raw: bytes, suffix: str, language: str = "auto") -> str:
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("请选择非空且不超过 8 MiB 的语音。")
    if not isinstance(suffix, str) or suffix.lower() not in SUFFIXES:
        raise ValueError("语音格式不支持。")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("请选择支持的语音语言。")
    state = status()
    if not state["ready"]:
        raise ValueError(state["reason"])
    if not _busy.acquire(blocking=False):
        raise ValueError("本机正在转写另一段语音，请稍后重试。")
    try:
        with tempfile.TemporaryDirectory(prefix="cr-asr-") as work:
            # No sender, group, original filename, or audio text in arguments or logs.
            path = Path(work) / ("input" + suffix.lower())
            path.write_bytes(raw)
            run = subprocess.run(["/usr/bin/python3", "-I", "-S", "-B", str(WORKER), path.name, language, str(LIMIT)],
                                 cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=TIMEOUT,
                                 env={"PATH":"/usr/bin:/bin", "LANG":"en_US.UTF-8", "HOME":work, "TMPDIR":work})
            if run.returncode:
                raise ValueError(_ERRORS.get(run.returncode, _ERRORS[5]))
            value = run.stdout.decode().strip()
            if not value or len(value)>12000 or any(ord(c)<32 for c in value):
                raise ValueError(_ERRORS[4])
            return value
    except subprocess.TimeoutExpired:
        raise ValueError("语音转写超时，请分段后重试。") from None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise ValueError(_ERRORS[5]) from None
    finally:
        _busy.release()
