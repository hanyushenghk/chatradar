"""Synchronous ChatRadar adapter for a dedicated, single-threaded browser worker.

Only the calling worker owns persistent storage. Every request reads its supplied
JSON snapshots and returns the exact replacements for a single IndexedDB commit.
"""
import base64
from datetime import datetime
import hashlib
from importlib.util import find_spec
import json
import sys
import threading
from types import SimpleNamespace
from urllib.parse import parse_qs

# These adapters are absent in the web distribution. Keep the existing fallback
# in digest.generate, so that every extract still has its numbered sources.
if find_spec("ai") is None:
    sys.modules["ai"] = SimpleNamespace(enabled=lambda: False)
if find_spec("local_qwen") is None:
    sys.modules["local_qwen"] = SimpleNamespace(installed=lambda: False)
if find_spec("provider") is None:
    sys.modules["provider"] = SimpleNamespace(status=lambda: dict(
        ready=False, provider="浏览器规则摘录", reason="网页版使用原文摘录，消息只在当前浏览器处理。"))

import recognition
from src.contracts import Invalid, SPACES, require
from src.domain import fresh
from src.http import ROUTES
from src.store import Store


_DISABLED = ("watch", "watchAudio", "watchImage", "receive")


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class BrowserStore(Store):
    def __init__(self, snapshots, now, media):
        # The native constructor creates directories and reads webhook credentials.
        self.now = lambda: now
        self.lock = threading.RLock()
        self._recognizing = threading.Lock()
        self._generation = self._watch_revision = 0
        self.hook = None
        self.snapshots = snapshots
        self.writes = {}
        self.jobs = {}
        self.media = media
        self.remaining_bytes = 34 * 1024 * 1024

    def _load(self, space):
        require(space in SPACES, "空间无效")
        raw = self.writes.get(space, self.snapshots.get(space))
        if raw is None:
            return fresh(space)
        # views.workspace mutates the projected messages, so decode anew each time.
        record = json.loads(raw)
        record["prefs"].update(dict.fromkeys(_DISABLED, False))
        return record

    def _save(self, space, state):
        require(space in SPACES, "空间无效")
        self.writes[space] = _json(state)

    def _watch_files(self):
        # No host filesystem or automatic reception in a web worker.
        pass

    def preferences(self, space, patch):
        if isinstance(patch, dict):
            require(not any(patch.get(k) for k in _DISABLED), "网页版不支持目录或企业群自动收件。")
        return super().preferences(space, patch)

    def _recognize(self, kind, raw, suffix, language):
        # Called only after Batch checked the per-message cache and media opt-ins.
        key = hashlib.sha256((kind + ":" + language + ":" + suffix).encode() + raw).hexdigest()
        if self.media is not None:
            text = self.media.get(key)
            if not isinstance(text, str) or not text.strip():
                raise ValueError("浏览器未识别出有效文字，可稍后重新导入。")
            return text
        if key not in self.jobs:
            if len(raw) > self.remaining_bytes:
                raise Invalid("附件解压后总量过大，请分批导入。")
            self.remaining_bytes -= len(raw)
            self.jobs[key] = dict(key=key, kind=kind, suffix=suffix, language=language,
                                  base64=base64.b64encode(raw).decode("ascii"))
        # Allow Batch to identify repeats within this dry run. Never saved.
        return key

    def _save_import(self, space, parsed, token):
        if self.jobs:
            return None
        return super()._save_import(space, parsed, token)

    def add(self, space, files):
        # The worker processes one synchronous request at a time. Never hold a
        # reference to a snapshot or media buffer across dispatches.
        previous = recognition.run
        try:
            recognition.run = self._recognize
            return super().add(space, files)
        finally:
            recognition.run = previous


def _request(request):
    require(isinstance(request, dict), "请求格式无效")
    name = request.get("path")
    require(isinstance(name, str), "路径无效")
    path, _, query = name.partition("?")
    payload = request.get("payload")
    method = "GET" if payload is None else "POST"
    action = ROUTES[method].get(path)
    require(action is not None, "路径不存在")
    params = parse_qs(query) if method == "GET" else payload
    require(isinstance(params, dict), "请求参数无效")
    snapshots = request.get("snapshots", {})
    media = request.get("media")
    require(isinstance(snapshots, dict) and (media is None or isinstance(media, dict)), "本地数据格式无效")
    now = datetime.fromisoformat(request["now"])
    store = BrowserStore(snapshots, now, media)
    if path == "/api/state":
        # Browser polling and a later reopen both catch up the latest edition.
        # Do not create reports during read-only date previews or dry runs.
        active = params.get("space", ["demo"])[0]
        require(active in SPACES, "空间无效")
        for space in SPACES:
            if (space == active or space in snapshots) and store._tick_space(space):
                store._run_digest(space)
    data = action(store, params)
    if store.jobs:
        return dict(jobs=list(store.jobs.values()))
    return dict(data=data, writes=store.writes)


def dispatch(request_json):
    try:
        return _json(_request(json.loads(request_json)))
    except Invalid as exc:
        return _json(dict(error=str(exc), writes={}))
    except Exception:
        # Neither imported text nor raw Python stack traces belong in the UI.
        return _json(dict(error="浏览器无法处理本次请求，请检查文件及本地存储后重试。", writes={}))
