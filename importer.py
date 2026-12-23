"""Parse a single WhatsApp export in memory. No archive members reach disk."""

import hashlib
import io
import json
import re
import stat
import unicodedata
import zipfile
import zlib
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

MAX_BYTES = 8 * 1024 * 1024
MAX_MESSAGES = 50_000
MAX_MEMBERS = 4096
MAX_NAME = 80
MAX_MEDIA_BYTES = 32 * 1024 * 1024  # total read budget per ZIP, including repeated references
AUDIO_SUFFIXES = frozenset({".opus", ".ogg", ".oga", ".wav", ".m4a", ".mp3", ".aac", ".caf", ".flac"})
IMAGE_SUFFIXES = frozenset({".png", ".jpeg", ".jpg", ".heic", ".heif", ".tiff", ".tif", ".webp"})
MEDIA_SUFFIXES = AUDIO_SUFFIXES | IMAGE_SUFFIXES
_ARCHIVE_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError,
                   zlib.error, RuntimeError, UnicodeError, OverflowError)
_MARKS = str.maketrans("", "", "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff")
_PREFIX = re.compile(
    r"^(?:WhatsApp[- ]Chat\s+(?:(?:with|mit)\s+|[-–—:]\s*)|WhatsApp\s*聊天(?:記錄|记录)?\s*[-–—:：]\s*"
    r"|Chat (?:de )?WhatsApp con |Conversa (?:do )?WhatsApp com |Discussion WhatsApp avec )",
    re.I,
)
_CLOCK = r"(?:[ap]\.?\s*m\.?|上午|下午|晚上|早上|凌晨|中午|午前|午後|오전|오후|ص|م|ÖÖ|ÖS)"
_HEADER = re.compile(
    r"^\s*(?:\[\s*)?(\d{1,4})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,4})"
    r"(?:日[，,]?\s*|\s*[，,،T]\s*|\s+)(?:(?:à|às|a las|um)\s+)?"
    rf"(?:({_CLOCK})\s*)?(\d{{1,2}})\s*[:：h.]\s*(\d{{2}})(?:[:：.](\d{{2}}))?(?:\s*({_CLOCK}))?"
    r"(?:\s+Uhr)?(?:\s*\]\s*(?:[-–—]\s*)?|\s+[-–—]\s+)(.*)$",
    re.I,
)
_SPEAKER = re.compile(r"^([^:：\r\n]{1,160})[:：]\s?(.*)$")
_OMITTED = re.compile(
    r"<?(?:media|image|video|audio|document|sticker|GIF|contact card) omitted>?"
    r"|<?(?:已省略(?:媒[体體](?:文件|檔案)?|图片|圖片|照片|视频|影片|音频|音訊)|省略媒体文件)>?"
    r"|<?(?:multimedia omitido|archivo multimedia omitido|m[íi]dia (?:oculta|omitida)|ficheiro multimédia omitido"
    r"|médias? omis|image omise|vidéo omise|fichier (?:média|multimédia) omis|medien (?:ausgeschlossen|weggelassen)"
    r"|bild weggelassen|تم حذف الوسائط)>?",
    re.I,
)
_ATTACHMENT = re.compile(
    r"<(?:attached|附件|附加檔案|已附加|adjunto|archivo adjunto|anexo|anexado|ficheiro anexado"
    r"|pièce jointe|fichier joint|anhang|angehängt|مرفق)\s*[：:]([^>\r\n]+)>"
    r"|([^\r\n]+)\s[（(](?:file attached|附件|文件已附加|已附加檔案|archivo adjunto|archivo adjuntado"
    r"|(?:arquivo|ficheiro) anexado|pièce jointe|fichier joint|datei angehängt|ملف مرفق)[)）]",
    re.I,
)
_SYSTEM = (
    "Messages and calls are end-to-end encrypted", "Messages to this group are now secured",
    "消息和通话已进行端到端加密", "訊息和通話均經過端對端加密",
    "Los mensajes y las llamadas están cifrados de extremo a extremo",
    "As mensagens e as chamadas são protegidas com a criptografia de ponta a ponta",
    "As mensagens e chamadas são protegidas com a criptografia de ponta a ponta",
    "As mensagens e chamadas são encriptadas ponto a ponto",
    "Les messages et les appels sont chiffrés de bout en bout",
    "Les messages et appels sont chiffrés de bout en bout",
    "Nachrichten und Anrufe sind Ende-zu-Ende-verschlüsselt",
    "Nachrichten und Anrufe sind Ende-zu-Ende verschlüsselt",
    "الرسائل والمكالمات مشفرة تمامًا بين الطرفين",
)


def _group_from(name):
    stem = name.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return _PREFIX.sub("", stem).strip()


def _path(name):
    name = unicodedata.normalize("NFC", name.replace("\\", "/").translate(_MARKS)).strip()
    if not name or name.startswith("/") or ".." in name.split("/") or re.match(r"^[a-z]:", name, re.I):
        raise ValueError("ZIP 含不安全路径或链接。")
    return name


def _member(archive):
    entries = archive.infolist()
    if len(entries) > MAX_MEMBERS:
        raise ValueError("ZIP 内文件过多，请改用不含媒体的导出。")
    texts = []
    for entry in entries:
        name = _path(entry.filename)
        if stat.S_ISLNK(entry.external_attr >> 16) or entry.orig_filename != entry.filename:
            raise ValueError("ZIP 含不安全路径或链接。")
        if (not entry.is_dir() and name.lower().endswith(".txt")
                and not any(p.startswith(".") or p == "__MACOSX" for p in name.split("/"))):
            texts.append(entry)

    def base(entry):
        return entry.filename.replace("\\", "/").rsplit("/", 1)[-1]

    # A text attachment can accompany the conversation. Never merge it as another group.
    candidates = [e for e in texts if base(e).lower() == "_chat.txt"]
    if not candidates:
        candidates = [e for e in texts if _PREFIX.match(base(e))] or texts
    if len(candidates) != 1:
        raise ValueError("无法唯一确定聊天 TXT，请单独选择聊天记录。")
    entry = candidates[0]
    if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError("不支持加密或特殊压缩格式，请导入 TXT。")
    if entry.file_size > MAX_BYTES or entry.file_size > 400 * max(1, entry.compress_size):
        raise ValueError("聊天文件展开后超过 8 MiB 或压缩比例异常。")
    with archive.open(entry) as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) != entry.file_size:
        raise ValueError("ZIP 内容不完整。")
    return base(entry), data


class _Attachments:
    """Only open a referenced member when the authorized callback requests it."""
    def __init__(self, archive):
        self.archive = archive
        self.remaining = MAX_MEDIA_BYTES
        self.exact, self.basenames = {}, {}
        for entry in archive.infolist():
            name = _path(entry.filename)
            if entry.is_dir() or any(p.startswith(".") or p == "__MACOSX" for p in name.split("/")):
                continue
            self.exact.setdefault(name, []).append(entry)
            self.basenames.setdefault(name.rsplit("/", 1)[-1], []).append(entry)

    def read(self, name):
        path = _path(name)
        if any(not p or p.startswith(".") or p == "__MACOSX" for p in path.split("/")):
            raise ValueError("附件路径无效。")
        # An explicit path is authoritative. Bare names must be unique across
        # all directories, including the archive root.
        index = self.exact if "/" in path else self.basenames
        entries = index.get(path, [])
        if len(entries) != 1:
            raise ValueError("未找到对应附件或存在同名附件。")
        entry = entries[0]
        if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("不支持加密或特殊压缩的附件。")
        if not 0 < entry.file_size <= min(MAX_BYTES, self.remaining, 400 * max(1, entry.compress_size)):
            raise ValueError("附件为空、过大、压缩比例异常或超过本次解压总量。")
        self.remaining -= entry.file_size
        try:
            with self.archive.open(entry) as stream:
                data = stream.read(entry.file_size + 1)
        except _ARCHIVE_ERRORS as exc:
            raise ValueError("无法读取 ZIP 内的附件。") from exc
        if len(data) != entry.file_size:
            raise ValueError("附件内容不完整。")
        return data


def _decode(raw):
    try:
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        text = raw.decode(encoding)
    except UnicodeError as exc:
        raise ValueError("无法识别编码，请另存为 UTF-8 文本。") from exc
    if "\x00" in text:
        raise ValueError("聊天记录中含二进制内容。")
    return text.replace("\r\n", "\n").replace("\r", "\n")


_ORDERS = {"mdy": "月/日/年", "dmy": "日/月/年", "ymd": "年/月/日", "ydm": "年/日/月"}


def _timestamp(header, order):
    a, b, c, prefix, hour, minute, second, suffix, _ = header.groups()
    # A labelled date has a fixed meaning. Numeric year-first dates can
    # coexist with a day- or month-first export (e.g. an ISO header).
    if "年" in header.string[header.end(1):header.start(2)] or (len(a) == 4 and order in ("dmy", "mdy")):
        order = "ymd"
    year, month, day = [(a, b, c)[order.index(k)] for k in "ymd"]
    if len(year) not in (2, 4) or len(month) > 2 or len(day) > 2:
        raise ValueError
    year = int(year) + (2000 if len(year) == 2 else 0)
    hour = int(hour)
    marker = prefix or suffix
    if marker:
        if prefix and suffix or not 1 <= hour <= 12:
            raise ValueError
        afternoon = (marker.lower().startswith("p") or marker.upper() in ("下午", "晚上", "午後", "오후", "م", "ÖS")
                     or (marker == "中午" and (hour == 12 or hour < 6)))
        hour = hour % 12 + (12 if afternoon else 0)
    return datetime(year, int(month), int(day), hour, int(minute), int(second or 0)).isoformat()


def _dates(text):
    """Intersect calendar-valid interpretations across headers. Retain no message content."""
    possible = set(_ORDERS)
    previous, backwards = {}, Counter()
    # Keep a first example, plus at most one distinguishing date per pair.
    examples = []
    equal = {(a, b) for a in possible for b in possible if a < b}
    year_first = iso_only = True
    for line in io.StringIO(text):
        header = _HEADER.match(line.translate(_MARKS))
        if not header:
            continue
        valid = {}
        for order in _ORDERS:
            try:
                valid[order] = _timestamp(header, order)
            except ValueError:
                continue
        if not valid:  # Bad clocks or impossible dates are skipped and counted by _parse_text.
            continue
        possible.intersection_update(valid)
        if not possible:
            raise ValueError("同一文件中混有不同的日期顺序，请分开导入。")
        label = header.string[header.start(1):header.end(3)]
        year_first &= len(header[1]) == 4 or "年" in label
        iso_only &= "年" in label or bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", label))
        for order in possible:
            date = valid[order][:10]
            if date < previous.get(order, date):
                backwards[order] += 1
            previous[order] = date
        distinct = {(a, b) for a, b in equal if a in possible and b in possible and valid[a] != valid[b]}
        if distinct or not examples:
            examples.append(valid)
            equal -= distinct
    if not examples:
        raise ValueError("未找到有效的聊天日期，请检查 WhatsApp 导出文件。")
    # One reversal can occur in a valid export. Only rule out repeated day
    # reversals when another interpretation has no reversals at all.
    if any(not backwards[k] for k in possible):
        possible = {k for k in possible if backwards[k] < 2}
    if iso_only and "ymd" in possible:
        possible = {"ymd"}
    orderings = ("ymd", "ydm", "mdy", "dmy") if year_first else _ORDERS
    sample = max(examples, key=lambda row: len({row[k] for k in possible}))
    options, seen = [], set()
    for order in orderings:
        if order not in possible:
            continue
        signature = tuple(row[order] for row in examples)
        if signature not in seen:
            seen.add(signature)
            options.append(dict(value=order, example=sample[order].replace("T", " ")))
    return dict(ambiguous=len(options) > 1, options=options, recommended=options[0]["value"])


def _group_name(group, inferred):
    group = unicodedata.normalize("NFC", (group.strip() or inferred).translate(_MARKS)).strip()
    # Allow joined emoji in titles while rejecting control characters and invisible-only names.
    visible = group.replace("\u200d", "").replace("\u200c", "").strip()
    if not visible or len(group) > MAX_NAME or not visible.isprintable():
        raise ValueError("请填写 1 至 80 字的可见群名。")
    return group


def _message(mid, group, at, sender, caption, parts):
    text = "\n".join(([caption] if caption else []) + [p["text"] for p in parts])
    row = dict(id=mid, group=group, at=at, sender=sender, text=text)
    if parts:
        row.update(media=parts[0]["kind"], caption=caption, parts=parts)
    return row


def _direct(group, raw, suffix, media_date, recognize):
    if not isinstance(media_date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", media_date):
        raise ValueError("请提供 YYYY-MM-DD 格式的附件日期。")
    try:
        at = datetime.fromisoformat(media_date + "T12:00:00").isoformat()
    except ValueError:
        raise ValueError("附件日期无效。") from None
    # File names and recognition results may change between imports.
    fingerprint = b"direct\0" + group.encode() + b"\0" + media_date.encode() + b"\0" + raw
    mid = hashlib.sha256(fingerprint).hexdigest()
    answer = recognize(mid, suffix, lambda: raw)
    if not answer or not answer[1].strip():
        raise ValueError("附件未能识别出文字。")
    parts = [dict(index=0, kind=answer[0], text=answer[1].strip())]
    row = _message(mid, group, at, "附件导入", "", parts)
    return dict(messages=[row], skipped=0, warnings=[])


def _check_file(name, raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ValueError("请选择非空且不超过 8 MiB 的文件。")
    return "." + name.rsplit(".", 1)[-1].lower() if isinstance(name, str) and "." in name else ""


@contextmanager
def _export(name, raw, suffix):
    if suffix not in (".txt", ".zip"):
        raise ValueError("仅支持 TXT 或 ZIP。")
    inferred = _group_from(name)
    if suffix == ".txt":
        yield inferred, _decode(raw), None
        return
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            inner, exported = _member(archive)
            if inner.lower() != "_chat.txt":
                inferred = _group_from(inner)
            yield inferred, _decode(exported), archive
    except _ARCHIVE_ERRORS as exc:
        raise ValueError("无法读取 ZIP 文件，请检查是否损坏。") from exc


def inspect_dates(name, raw):
    """Inspect only the chat text, never open or recognize archive attachments."""
    with _export(name, raw, _check_file(name, raw)) as (_, text, _archive):
        return _dates(text)


def parse_file(name, raw, group="", order="auto", *, recognize=None, media_date="", strict_dates=False):
    """Parse a local export. The optional recognizer pulls bytes synchronously."""
    if not isinstance(group, str) or not isinstance(order, str) or (order != "auto" and order not in _ORDERS):
        raise ValueError("群名或日期格式无效。")
    suffix = _check_file(name, raw)
    if suffix in MEDIA_SUFFIXES and recognize is not None:
        return _direct(_group_name(group, "附件导入"), raw, suffix, media_date, recognize)
    with _export(name, raw, suffix) as (inferred, text, archive):
        attachments = _Attachments(archive) if archive is not None and recognize is not None else None
        return _parse_text(_group_name(group, inferred), text, order, attachments, recognize, strict_dates)


def _caption(lines):
    """Strip standalone leading markers only. Quoted references within text survive."""
    first, refs = 0, []
    for line in lines:
        label = line.strip().translate(_MARKS).strip()
        match = _ATTACHMENT.fullmatch(label)
        if match:
            refs.append((match[1] or match[2]).strip())
        elif label and not _OMITTED.fullmatch(label):
            break
        first += 1
    return "\n".join(lines[first:]).strip(), refs


def _parse_text(group, text, order, attachments=None, recognize=None, strict_dates=False):
    warnings, result, occurrences = [], [], Counter()
    if group.lower() == "_chat":
        warnings.append("默认文件名无法区分群聊，导入其他群时请指定不同群名。")
    if order == "auto":
        info = _dates(text)
        order = info["recommended"]
        if info["ambiguous"]:
            choices = "、".join(_ORDERS[item["value"]] for item in info["options"])
            if strict_dates:
                raise ValueError(f"日期顺序不明确，请手动选择日期顺序（{choices}）后再导入。")
            warnings.append(f"日期顺序不明确，已按{_ORDERS[order]}解析。请核对日期，可选{choices}。")

    skipped = invalid = orphan = 0
    pending = None

    def flush():
        nonlocal skipped
        if pending is None:
            return
        at, sender, lines = pending
        original = "\n".join(lines).strip()
        body, refs = _caption(lines)
        if original.startswith(_SYSTEM) or not (body or (attachments and refs)):
            skipped += 1
            return
        if len(result) >= MAX_MESSAGES:
            raise ValueError("单文件超过 5 万条消息，请分批导入。")
        # Keep the V0.2 fingerprint even when re-importing with recognition enabled.
        fields = [group, at, sender, original]
        fingerprint = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        occurrences[fingerprint] += 1
        # Two identical messages in one export survive, but importing that same file is idempotent.
        msg_id = hashlib.sha256(fingerprint + b"\0" + str(occurrences[fingerprint]).encode()).hexdigest()
        parts = []
        if attachments:
            for index, name in enumerate(refs):
                suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
                if suffix in MEDIA_SUFFIXES:
                    answer = recognize(msg_id, suffix, lambda name=name: attachments.read(name))
                    if answer and answer[1].strip():
                        parts.append(dict(index=index, kind=answer[0], text=answer[1].strip()))
        if not body and not parts:
            skipped += 1
            return
        result.append(_message(msg_id, group, at, sender, body, parts))

    for raw_line in io.StringIO(text):
        line = raw_line.rstrip("\n")
        header = _HEADER.match(line.translate(_MARKS))
        if not header:
            if pending is not None:
                pending[2].append(line)
            elif line.strip():
                orphan += 1
            continue
        flush()
        pending = None
        try:
            at = _timestamp(header, order)
        except ValueError:
            invalid += 1
            skipped += 1
            continue
        match = _SPEAKER.match(header[9])
        if match and match[1].strip() and not header[9].startswith(_SYSTEM):
            pending = (at, match[1].strip(), [match[2]])
        else:
            skipped += 1
    flush()
    if not result:
        raise ValueError("未找到有效消息，请检查 WhatsApp 文本格式及日期顺序。")
    if invalid:
        warnings.append(f"跳过 {invalid} 条日期或时间无效的记录，请确认日期顺序。")
    if orphan:
        warnings.append(f"忽略 {orphan} 行无法归入消息的文字。")
    return {"messages": result, "skipped": skipped, "warnings": warnings}
