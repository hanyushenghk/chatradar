"""Workspace defaults, input rules and deterministic message selection."""

import re

import demo

from .contracts import MAX_RECORDS, Invalid, require


def fresh(space):
    sample = space == "demo"
    return dict(messages=[], lastImport=None, reports=[], inbox=[], seen={}, prefs={
        "keywords": ["AI 视频", "SEO", "Shopify"] if sample else [],
        "exclude": [], "following": [], "done": [], "time": "08:00",
        "schedule": sample, "watch": False, "watchAudio": False, "watchImage": False,
        "receive": False, "autoDigest": False,
    })


def clean_patch(space, patch):
    require(isinstance(patch, dict) and patch, "请选择需要更新的设置")
    cleaned = {}
    for key, value in patch.items():
        if key in ("schedule", "watch", "watchAudio", "watchImage", "receive", "autoDigest"):
            require(type(value) is bool, "开关值无效")
            require(not (key.startswith("watch") and value and space != "personal"), "仅个人空间可接收目录文件")
            require(not (key == "receive" and value and space != "personal"), "仅个人空间可接收授权群消息")
        elif key == "time":
            require(isinstance(value, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value),
                    "请选择有效的时间，例如 08:00")
        elif key in ("keywords", "exclude", "following", "done"):
            tags = key in ("keywords", "exclude")
            limit, width = (100, 120) if tags else (MAX_RECORDS, 256)
            require(isinstance(value, list) and len(value) <= limit, "列表格式错误或条目过多")
            require(all(isinstance(s, str) and 0 < len(s.strip()) <= width
                        and not re.search(r"[\x00-\x1f\ud800-\udfff]", s) for s in value),
                    "条目存在空值、无效字符或过长")
            value = list(dict.fromkeys(s.strip() for s in value))
        else:
            raise Invalid("未知设置")
        cleaned[key] = value
    return cleaned


def messages_for(space, data, today):
    if space == "personal":
        return data["messages"]
    rows = demo.messages(today)
    if data.get("demoDate") == str(today):
        rows.extend(data["messages"])
        rows.sort(key=lambda m: m["at"])
    return rows


def merge_events(data, rows, ignored):
    # Keep the first delivery of an ID, including retries within one request.
    known = {msg["id"] for msg in data["messages"]}
    added = 0
    for msg in rows:
        if msg["id"] not in known:
            data["messages"].append(msg)
            known.add(msg["id"])
            added += 1
    if len(known) > MAX_RECORDS:
        raise OSError("收件空间已满")
    if added:
        data["messages"].sort(key=lambda msg: msg["at"])
    return dict(added=added, duplicates=len(rows) - added, ignored=ignored)
