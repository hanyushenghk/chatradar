"""Decode, preview and merge exports. Recognition runs during preparation only."""

import base64
import binascii
import re

import importer
import recognition

from .contracts import MAX_FILE, MAX_RECORDS, Invalid, require, stamp
from .reports import invalidate_sources


def validate_batch(space, items):
    require(space == "personal", "仅个人空间可以导入")
    require(isinstance(items, list) and 1 <= len(items) <= 20, "每批请选择 1 至 20 个文件")


def file_bytes(item):
    require(isinstance(item, dict), "文件格式无效")
    name = item.get("name")
    require(isinstance(name, str) and 0 < len(name) <= 255
            and not re.search(r"[/\\\x00-\x1f\ud800-\udfff]", name), "文件名无效")
    data = item.get("data")
    if isinstance(data, bytes):  # Already read from the local inbox.
        raw = data
    else:
        require(isinstance(data, str) and len(data) <= ((MAX_FILE + 2) // 3) * 4, "文件无效或超过 8 MiB")
        try:
            raw = base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error):
            raise Invalid("文件编码无效") from None
    require(len(raw) <= MAX_FILE, "单个文件不能超过 8 MiB")
    return name, raw


def preview(space, items):
    """Return only date choices, without running models or writing to either space."""
    validate_batch(space, items)
    results = []
    for item in items:
        try:
            name, raw = file_bytes(item)
            result = (importer.inspect_dates(name, raw) if name.casefold().endswith((".txt", ".zip"))
                      else dict(ambiguous=False))
        except ValueError as exc:
            result = dict(ambiguous=False, error=str(exc) or "文件无效")
        except Exception:
            result = dict(ambiguous=False, error="无法检查日期，请检查文件。")
        results.append(result)
    return dict(results=results)


def read_export(item, recognize=None):
    name, raw = file_bytes(item)
    group = item.get("group", "")
    order = item.get("order", "auto")
    require(isinstance(group, str) and len(group) <= 80
            and not re.search(r"[\x00-\x1f\ud800-\udfff]", group), "群名无效或超过 80 字")
    require(order in ("auto", "dmy", "mdy", "ymd", "ydm"), "日期顺序无效")
    return importer.parse_file(name, raw, group.strip(), order, recognize=recognize,
                               media_date=item.get("mediaDate", ""), strict_dates=True)


def failure(name, message):
    return dict(name=name, added=0, duplicates=0, skipped=0, warnings=[], error=message)


def prepare(items, batch=None):
    parsed_items = []
    for item in items:
        display = item.get("name") if isinstance(item, dict) else None
        if not isinstance(display, str) or re.search(r"[/\\\x00-\x1f]", display):
            display = "未命名文件"
        result = failure(display[:255], "")
        rows = []
        try:
            require(isinstance(item, dict), "文件格式无效")
            if batch and recognition.enabled(item):
                recognize, tag = batch.prepare(item, result)
                parsed = read_export(item, recognize)
                tag(parsed["messages"])
            else:
                parsed = read_export(item)
            rows = parsed["messages"]
            result["warnings"].extend(parsed["warnings"])
            result["skipped"] = parsed["skipped"]
        except ValueError as exc:
            result["error"] = " ".join(result["warnings"] + [str(exc) or "无法识别文件"])
        except Exception:
            result["error"] = "处理文件失败，请重新导出"
        parsed_items.append((result, rows))
    return parsed_items


def commit_import(state, parsed_items, now):
    results = []
    revised = set()
    existing = {m["id"]: m for m in state["messages"]}
    latest = None
    for result, rows in parsed_items:
        results.append(result)
        if not rows:
            continue
        new = {m["id"]: m for m in rows if m["id"] not in existing}
        if len(existing) + len(new) > MAX_RECORDS:
            result["error"] = "本地空间最多保存 10 万条消息，请分批整理"
            continue
        changed = {r["id"] for r in rows if r["id"] in existing and
                   r.get("parts") and recognition.augment(existing[r["id"]], r)}
        updated = len(changed)
        revised.update(changed)
        latest = max(latest or "", max(r["at"][:10] for r in rows))
        state["lastImport"] = stamp(now)
        result.update(added=len(new), duplicates=len(rows)-len(new)-updated)
        if "media" in result:
            result["updated"] = updated
        state["messages"].extend(new.values())
        existing.update(new)
    if revised:
        invalidate_sources(state, existing, revised)
    state["messages"].sort(key=lambda m: m["at"])
    return results, latest


def merge(state, items, now):
    return commit_import(state, prepare(items), now)
