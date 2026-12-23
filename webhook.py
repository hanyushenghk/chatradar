"""Inbound-only WhatsApp Business group adapter. No network requests."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import os
import re


MAX_BODY = 1024 * 1024
PATH = "/webhooks/whatsapp"
_PREFIX = "CHATRADAR_WA_"


def _valid(value, size):
    return isinstance(value, str) and 0 < len(value) <= size and value == value.strip() and value.isprintable()


def _fingerprint(*parts):
    wire = json.dumps(parts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(wire.encode("ascii")).hexdigest()


def _unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("重复字段")
    return data


@dataclass(frozen=True, repr=False)
class Config:
    business: str
    phone: str
    groups: dict
    secret: bytes = field(repr=False)
    token: bytes = field(repr=False)

    @property
    def scope(self):
        return _fingerprint("scope", self.business, self.phone, self.groups)

    def challenge(self, query):
        mode, token, challenge = (query.get("hub." + k, []) for k in ("mode", "verify_token", "challenge"))
        if (mode == ["subscribe"] and len(token) == len(challenge) == 1
                and re.fullmatch(r"[0-9]{1,64}", challenge[0])
                and hmac.compare_digest(self.token, token[0].encode("utf-8"))):
            return challenge[0].encode("ascii")
        return None

    def authenticated(self, raw, signature):
        if not re.fullmatch(r"sha256=[a-f0-9]{64}", signature):
            return False
        expected = hmac.new(self.secret, raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature[7:])


def configured():
    """Incomplete or ambiguous authorization fails closed. Never echo settings."""
    def env(name):
        return os.environ.get(_PREFIX + name, "")

    business, phone = env("WABA_ID"), env("PHONE_NUMBER_ID")
    secret, token = env("APP_SECRET"), env("VERIFY_TOKEN")
    if (not all(re.fullmatch(r"[0-9]{1,48}", value) for value in (business, phone))
            or not all(_valid(value, 512) and len(value) >= 16 for value in (secret, token))
            or secret == token):
        return None
    try:
        groups = json.loads(env("GROUPS"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    if (not isinstance(groups, dict) or not 1 <= len(groups) <= 100
            or not all(_valid(k, 512) and _valid(v, 80) for k, v in groups.items())
            or len(set(groups.values())) != len(groups)):
        return None
    return Config(business, phone, groups, secret.encode(), token.encode())


def _message(item, config, sample):
    group_id, mid, sender = (item.get(k) for k in ("group_id", "id", "from"))
    text, ts = item.get("text"), item.get("timestamp")
    if (not _valid(group_id, 512) or group_id not in config.groups
            or not _valid(mid, 512) or not _valid(sender, 128)
            or item.get("type") != "text" or not isinstance(text, dict)
            or not isinstance(ts, (str, int)) or not re.fullmatch(r"[0-9]{1,11}", str(ts))):
        return None
    body = text.get("body")
    if (not isinstance(body, str) or not 0 < len(body) <= 16384 or not body.strip()
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", body)):
        return None
    try:
        sent = datetime.fromtimestamp(int(ts)).isoformat(timespec="seconds")
    except (OSError, OverflowError, ValueError):
        return None

    # No phone numbers, participant profile names, WABA or raw group IDs in stored metadata.
    source = "demo-whatsapp" if sample else "whatsapp"
    uid = source + "_" + _fingerprint(config.business, config.phone, mid)
    identity = json.dumps([config.business, config.phone, group_id, sender]).encode()
    alias = "成员 " + hmac.new(config.secret, identity, hashlib.sha256).hexdigest()[:8]
    return dict(id=uid, group=config.groups[group_id], sender=alias,
                text=body, at=sent, source=source)


def parse(raw, config, *, sample=False):
    """Caller must authenticate raw bytes before parsing live requests."""
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if (not isinstance(data, dict) or data.get("object") != "whatsapp_business_account"
            or not isinstance(data.get("entry"), list)):
        raise ValueError("事件结构无效")
    rows, ignored = [], 0
    for entry in data["entry"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("changes"), list):
            raise ValueError("变更结构无效")
        for change in entry["changes"]:
            if not isinstance(change, dict) or change.get("field") != "messages":
                continue
            value = change.get("value")
            if not isinstance(value, dict) or not isinstance(value.get("messages", []), list):
                raise ValueError("消息结构无效")
            messages = value.get("messages", [])
            meta = value.get("metadata")
            if (entry.get("id") != config.business or value.get("messaging_product") != "whatsapp"
                    or not isinstance(meta, dict) or meta.get("phone_number_id") != config.phone):
                ignored += len(messages)
                continue
            for item in messages:
                row = _message(item, config, sample) if isinstance(item, dict) else None
                if row is not None:
                    rows.append(row)
                else:
                    ignored += 1
    return rows, ignored


def simulate(now):
    """A fixed, local-only fixture. A client can never select the sender or payload."""
    config = Config("1001", "1002", {"a": "独立站卖家交流", "b": "跨境工具工坊"},
                    b"synthetic-fixture", b"unused")
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    messages = []
    for i, (group, text) in enumerate([
        ("a", "我们每周要给 200 张商品图翻译文字，想批量保留原来的排版。"),
        ("b", "我们也在找图片翻译插件，如果能保留字体，每月愿意付 39 美元。"),
        ("a", "请在周五前发一份支持德语和西语的试用报价。"),
        (None, "虚构私聊，不应进入工作区。"),
    ]):
        sent = max(start, now - timedelta(minutes=max(0, 2 - i)))
        msg = {"from": str(8000 + i), "id": f"demo-{now.date()}-{i}", "type": "text",
               "timestamp": str(int(sent.timestamp())), "text": {"body": "[多语言商品图批量翻译需求] " + text}}
        if group is not None:
            msg["group_id"] = group
        messages.append(msg)
    change = {"field": "messages", "value": {
        "messaging_product": "whatsapp", "metadata": {"phone_number_id": config.phone},
        "messages": messages}}
    payload = {"object": "whatsapp_business_account", "entry": [{"id": config.business, "changes": [change]}]}
    return parse(json.dumps(payload).encode(), config, sample=True)
