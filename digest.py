"""Grounded cross-group digest. The scheduler may save the result locally."""
import os
import re
import threading
import tarfile
import unicodedata

import local_qwen
import provider

_busy = threading.Lock()
_TAG = re.compile(r"^\[[^\]\n]{1,96}\]\s*")
_SIGNAL = re.compile(r"预算|美元|付费|愿意|截止|请在|报价|\d|budget|pay|deadline", re.I)
_NUM = re.compile(r"\d+(?:\.\d+)?")
_MAX_TOPICS = 4
_MEDIA_DAYS = re.compile(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|tonight)\b")
# Require the value AND the unit. A dollar amount cannot be recast as yuan.
_FACT = re.compile(
    r"(?:[$¥€£]|usd|hkd|eur|cny)\d+(?:\.\d+)?|"
    r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九十百千]+)"
    r"(?:个月|星期|小时|分钟|周|天|年|美元|港元|欧元|美金|元|英镑|人民币|%|usd|hkd|cny|eur)|"
    r"(?:星期|周)[一二三四五六日天]|今天|明天|后天|下周|上周|昨天|今晚|明晚")
_DOUBT = re.compile(r"无法确认|不确定|尚未|不能确定|待确认|未证实|不清楚|还在观察|未确认|uncertain|unconfirmed")
_NEGATION = re.compile(r"取消|取消了|改期|暂停|推迟|延期|撤回|下架|拒绝|不同意")
_CONDITION = re.compile(
    r"如果|只要|除非|前提|[条條]件是|才[会會]|才[愿願]意|若|要是|[仅僅][当當]|得先"
    r"|\b(?:if|provided|unless|as long as|on condition|si|se|caso|wenn|falls|sofern|sous condition)\b", re.I)
_PAYMENT = re.compile(
    r"付|[买買]|订阅|訂閱|报价|報價|[预預]算|元|美金|英镑|人民币|[$¥€£]"
    r"|\b(?:pay|buy|purchase|subscribe|price|budget|usd|hkd|cny|eur|pagar\w*|comprar\w*"
    r"|payer\w*|paier\w*|ach[eè]ter\w*|(?:be)?zahlen|kaufen|euros?)\b", re.I)



def _backend():
    # An explicit provider choice must never silently switch to another model.
    if os.environ.get("CHATRADAR_MODEL", "").strip():
        return provider
    return local_qwen if local_qwen.installed() else provider


def status():
    return _backend().status()


def _normal(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _choose(state):
    """Pick several relevant topics, with original evidence from distinct groups."""
    day = state["date"]
    by_id = {m["id"]:m for m in state["messages"] if m["at"][:10] == day}
    topics = state["brief"]["topics"]
    allowed = {i for topic in topics for i in topic["ids"] if i in by_id}
    # The dashboard and scheduled report keep *every* flag. Additionally reserve
    # space for rare, actionable messages in the much shorter model input.
    weights = {"商机": 5, "付款": 4, "报价": 3, "截止日期": 2, "需回复": 1}
    scores = {}
    for flag in state["brief"].get("important", []):
        mid = flag["id"]
        if mid in allowed:
            scores[mid] = max((weights.get(k, 0) for k in flag["kinds"]), default=0)
            if _conditional(by_id[mid]):
                scores[mid] += 6
    # Keep the existing order for the fixed tutorial, whose citations are scripted.
    if state["space"] == "demo":
        scores.clear()
    if scores:
        topics = sorted(topics, key=lambda t: max(
            (scores.get(i, 0) for i in t["ids"]), default=0), reverse=True)
    # The simulated event is intentionally prominent in the demo only.
    if state["space"] == "demo" and state.get("demoActive"):
        topics = sorted(topics, key=lambda t: not any(
            by_id.get(i, {}).get("source") == "demo-whatsapp" for i in t["ids"]))
    selected, seen = [], set()
    for topic in topics:
        candidates = {}
        for mid in sorted(topic["ids"], key=lambda i: scores.get(i, 0), reverse=True):
            if mid not in allowed:
                continue
            row = by_id[mid]
            key = _normal(re.sub(r"^(?:转发|已转发|Forwarded)[:：\s]+", "", _TAG.sub("", row["text"]), flags=re.I))
            if key not in seen and key:
                candidates.setdefault(key, row)
        if not candidates:
            continue
        rows, groups = [], set()
        while candidates and len(rows) < 3:
            if not rows:
                key = next(iter(candidates))
            else:
                key = max(candidates, key=lambda k: (
                    candidates[k]["group"] not in groups,
                    bool(_DOUBT.search(k) or _NEGATION.search(k)),
                    bool(_SIGNAL.search(k)), candidates[k]["at"]))
            m = candidates.pop(key)
            groups.add(m["group"])
            rows.append(m)
            seen.add(key)
        selected.append(rows)
        if len(selected) == _MAX_TOPICS:
            break
    return selected, len(allowed)


def _range(start, length):
    return f"〔{start}〕" if length == 1 else f"〔{start}–{start+length-1}〕"


def _facts(value):
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", _normal(value)).replace(" ", "")
    return set(_NUM.findall(text)), set(_FACT.findall(text))


def _check(text, rows):
    """Reject invented numbers, model-created citations and control sequences."""
    if not isinstance(text, str) or not 3 <= len(text.strip()) <= 1800 or not re.search(
            r"[\u3400-\u9fff]", text) or re.search(
                r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff〔〕]|<\||\[\d+\]|</?think>", text, re.I):
        raise ValueError("摘要格式异常。")
    evidence = " ".join(_TAG.sub("", m["text"]) for m in rows)
    if any(not stated <= original for stated,original in zip(_facts(text), _facts(evidence))):
        raise ValueError("摘要中的数字、货币或期限与原文不符。")
    media = " ".join(m["text"] for m in rows if m.get("media"))
    if media:
        # Keep the exact transcription when dates, identifiers or amounts are dropped.
        days = lambda s: set(_MEDIA_DAYS.findall(_normal(s)))
        if (any(not need <= stated for need,stated in zip(_facts(media),_facts(text)))
                or not days(media) <= days(text)):
            raise ValueError("摘要遗漏了附件中的数字或期限。")
    if any(rule.search(evidence) and not rule.search(text) for rule in (_DOUBT, _NEGATION)):
        raise ValueError("原文有不确定或取消的内容。")
    return text.strip()


def _label(rows):
    match = _TAG.match(rows[0]["text"])
    if match:
        return match.group().strip()[1:-1][:36] + " · "
    return ""


def _conditional(row):
    body = _TAG.sub("", row["text"])
    return _CONDITION.search(body) and _PAYMENT.search(body)


def _extract(rows):
    snippets = []
    for m in rows:
        body = " ".join(_TAG.sub("", m["text"]).split())
        if _conditional(m):
            # Never cut away a condition while leaving an apparent commitment.
            snippets.append("「" + body + "」" if len(body) <= 260 else "含付费条件，请查看完整原文。")
        elif m.get("media"):
            quoted = body if len(body) <= 320 else body[:155]+" … "+body[-155:]
            snippets.append("附件识别「"+quoted+"」")
        else:
            snippets.append("「" + body[:64] + ("…" if len(body)>64 else "") + "」")
    return " ".join(snippets)


def _compose(backend, batch, start):
    # Conditional payment claims stay verbatim and outside the model's inputs.
    evidence, quotes = [], []
    for offset, row in enumerate(batch):
        if _conditional(row):
            quotes.append("付费条件原文" + _range(start + offset, 1) + " " + _extract([row]))
        else:
            evidence.append(row)
    if not evidence:
        raise ValueError("仅包含有条件的付费意向。")
    value = _check(backend.summarize(evidence), evidence)
    return " ".join([" ".join(value.split()), *quotes, _range(start, len(batch))])


def generate(state):
    batches, total = _choose(state)
    if not batches:
        raise ValueError("当天没有可供整理的消息，请检查导入日期和排除词。")
    if not _busy.acquire(blocking=False):
        raise ValueError("本机正在生成另一份简报，请稍后再试。")
    try:
        rows = [m for batch in batches for m in batch]
        result = dict(ids=[m["id"] for m in rows], total=total,
                      groups=len({m["group"] for m in rows}))
        backend = _backend()
        info = backend.status()
        lines = []
        start = 1
        for batch in batches:
            lines.append(_label(batch)+_extract(batch)+" "+_range(start,len(batch)))
            start += len(batch)
        result.update(mode="extract",provider=info["provider"],summary="\n".join(lines),
                      reason=info["reason"] or "本机模型未就绪。")
        if not info["ready"]:
            return result
        fallbacks = 0
        try:
            # Keep the small model focused on a single coherent subject per pass.
            # The backend, never the generated text, assigns the source ranges.
            if backend is local_qwen:
                start, output = 1, []
                for idx,batch in enumerate(batches):
                    try:
                        output.append(_label(batch) + _compose(backend, batch, start))
                    except ValueError:
                        output.append("原文摘录 · " + lines[idx])
                        fallbacks += 1
                    start += len(batch)
                if fallbacks == len(batches):
                    raise ValueError("摘要无法核验。")
                summary = "\n".join(output)
            else:
                summary = _compose(backend, rows, 1)
            reason = "模型按重点议题取样，数字、意向与期限请核对原文。"
            if backend is local_qwen and any(len(m["text"])>260 for m in rows):
                reason = "部分长消息已截取。数字、意向与期限请核对原文。"
            if fallbacks:
                reason = f"{fallbacks} 个议题未通过核对，已改用原文摘录。" + reason
            result.update(mode="model",summary=summary,reason=reason)
        except (ValueError, RuntimeError, OSError, tarfile.TarError):
            result["reason"] = "模型未能完成可靠的摘要，已改为本机原文摘录。"
        return result
    finally:
        _busy.release()
