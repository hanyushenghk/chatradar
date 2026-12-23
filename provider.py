"""Explicit local Ollama or Apple's device-only language model for daily briefs."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

import ai

_ROOT = Path(__file__).resolve().parent
_APPLE = "Apple 设备端模型"
_OLLAMA = "Ollama"
_SWIFT = "/usr/bin/swift"
_FAILED = "设备端模型未能生成简报，请稍后重试。"
_ERRORS = {
    "disabled": "这台 Mac 未开启 Apple 智能。",
    "not_ready": "设备端模型尚未就绪，请稍后重新检测。",
    "ineligible": "当前设备不支持 Apple 智能。",
    "language": "当前设备端模型无法处理这份中文简报。",
    "busy": "设备端模型正忙，请稍后重试。",
    "length": "所选消息超过模型可处理的长度。",
    "refused": "设备端模型未能处理这组消息。",
    "unavailable": "设备端模型当前不可用。",
    "failed": _FAILED,
}


def _source_and_cache():
    # Never launch a downloaded or previously compiled helper from the data folder.
    source = _ROOT / "native" / "LocalModel.swift"
    cache = _ROOT / ".local" / "swift-modules"
    for path in (source.parent, source, cache.parent, cache):
        if path == cache.parent or path == cache:
            path.mkdir(mode=0o700, exist_ok=True)
        info = path.lstat()
        correct_type = stat.S_ISREG if path == source else stat.S_ISDIR
        if (not correct_type(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022):
            raise ValueError("请检查本机模型源码及缓存目录的所有者、权限和链接。")
    return source, cache


def _apple(payload=None):
    if sys.platform != "darwin" or int(os.uname().release.split(".")[0]) < 25:
        raise ValueError("Apple 设备端模型需要 macOS 26 或以上，也可配置本机 Ollama。")
    command = "status" if payload is None else "summarize"
    try:
        source, cache = _source_and_cache()
        result = subprocess.run(
            [_SWIFT, "-module-cache-path", str(cache), str(source), command],
            input=payload or b"", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=25 if payload is None else 45, cwd=str(_ROOT),
            env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                 "TMPDIR": str(cache), "LANG": "en_US.UTF-8"},
        )
    except subprocess.TimeoutExpired:
        raise ValueError("设备端模型超时，请稍后重试。") from None
    except OSError:
        raise ValueError("未能启动 Swift，请检查开发工具及模型文件权限。") from None
    if result.returncode:
        raise ValueError("设备端模型启动失败，请检查 Swift 和 macOS 26 SDK。")
    try:
        if len(result.stdout) > 16384:
            raise ValueError
        reply = json.loads(result.stdout)
        if not isinstance(reply, dict) or not isinstance(reply.get("code"), str):
            raise ValueError
    except (ValueError, RecursionError):
        raise ValueError(_FAILED) from None
    if reply["code"] != ("ready" if payload is None else "ok"):
        raise ValueError(_ERRORS.get(reply["code"], _FAILED))
    return reply.get("summary")


def _check_ollama():
    model = ai._model()
    if not model:
        raise ValueError("请设置受支持的本机 Ollama 模型名。")
    try:
        info = ai._post("/api/show", {"model": model}, timeout=4)
    except ValueError:
        raise ValueError("无法检测本机 Ollama，请确认服务已启动且指定模型可用。") from None
    # Match ai.summarize's local-only checks. Generation repeats them before sending data.
    details = info.get("details")
    if (info.get("remote_host") or info.get("remote_model") or info.get("manifests")
            or not isinstance(details, dict) or details.get("format") != "gguf"
            or not info.get("model_info")):
        raise ValueError("无法确认模型为本机 GGUF 模型。")


def _use_ollama():
    # A bad explicit configuration must not silently switch the user's provider.
    return bool(os.environ.get("CHATRADAR_MODEL", "").strip())


def status():
    """Probe readiness without supplying chat data or performing inference."""
    name = _OLLAMA if _use_ollama() else _APPLE
    try:
        if name == _OLLAMA:
            _check_ollama()
        else:
            _apple()
    except ValueError as exc:
        return {"ready": False, "provider": name, "reason": str(exc)}
    return {"ready": True, "provider": name, "reason": ""}


def summarize(messages):
    """Return a Chinese model reply or a safe ValueError. No automatic retries."""
    if not isinstance(messages, list) or not 1 <= len(messages) <= 30:
        raise ValueError("请为简报选择 1 至 30 条原文。")
    if any(not isinstance(row, dict) or not isinstance(row.get("text"), str)
           or not row["text"].strip() for row in messages):
        raise ValueError("简报缺少有效的原文。")
    clipped = False
    if _use_ollama():
        value = ai.summarize(messages)
    else:
        # Shared masking of group and author fields. No IDs, real names or tokens in argv.
        encoded, clipped = ai._quoted(messages)
        rows = json.loads(encoded)
        width = 1200 // len(rows)
        for row in rows:
            row[0] = row[0][11:16]
            if len(row[-1]) > width:
                row[-1] = row[-1][:width] + "…"
                clipped = True
        try:
            raw = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except UnicodeError:
            raise ValueError("消息编码无效，无法处理。") from None
        value = _apple(raw)
    if (not isinstance(value, str) or len(value) > 2000 or not value.strip()
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]|</?think>", value, re.I)
            or not re.search(r"[\u3400-\u9fff]", value.removeprefix("（部分长消息已截取）"))):
        raise ValueError("模型没有返回有效的中文简报。")
    return ("（部分长消息已截取）" if clipped else "") + value.strip()
