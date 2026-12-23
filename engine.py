"""Local extractive daily briefs. All evidence IDs refer to the input messages."""

from collections import Counter, defaultdict
from hashlib import sha256
import re
from unicodedata import normalize

from priority import classify


_LABEL = re.compile(r"^[\[【]([^\]】\r\n]{1,96})[\]】]\s*(.+)$", re.DOTALL)
_FORWARD = re.compile(r"^(?:forwarded(?: many times)?|已转发|轉發|转发)(?:\s*[:：]\s*|\s+)", re.I)
_CJK = r"\u3400-\u9fff"
_TAG = re.compile(r"(?<!\w)#([^\W\d_][\w-]{1,63})")
_BRIDGE = re.compile(r"(?<=[" + _CJK + "]) (?=[a-z0-9])|(?<=[a-z0-9]) (?=[" + _CJK + "])")
_WORD = re.compile(r"[a-z][a-z0-9_-]{2,47}")
_GENERIC = set("""
    and the how why this here from which for should are you have can could will our
    would people just looking need want some please today yesterday tomorrow now anyone
    has does where when about what with available anyone any not new all who there
    thanks update help like know would send get one that more info was into found
    app website make ready use using also your want see reply good were best latest
    https http www com
""".split())

# Specific, stable anchors take precedence over broad interest terms. Unrelated
# imports and preference order do not change the IDs of these topics.
_ANCHORS = [
    ("ai-video", r"(?<![a-z])ai ?(?:视频|video)|视频生成|文生视频|图生视频"),
    ("ai-image", r"(?<![a-z])ai ?(?:图片|绘图|image)|图像生成|文生图"),
    ("shopify", r"(?<![a-z])shopify(?![a-z])"),
    ("seo", r"(?<![a-z])seo(?![a-z])|搜索引擎优化|搜索流量|自然搜索|搜索排名|search engine optimization|organic search"),
    ("whatsapp", r"(?<![a-z])whats ?app(?![a-z])"),
    ("subtitle", r"字幕|subtitles?|captions?"),
    ("hiking", r"徒步|hiking"),
    ("delivery", r"快递|物流|运费|shipping|delivery"),
    ("meeting", r"例会|会议|周会|开会|meeting"),
    ("invoice", r"发票|invoice"),
    ("exchange", r"汇率|exchange rate"),
    ("tuition", r"学费|tuition"),
]
_ANCHORS = [(name, re.compile(pattern)) for name, pattern in _ANCHORS]
_BRAND = re.compile(
    r"(?<![a-z])(chatgpt|openai|claude|gemini|midjourney|stripe|paypal|tiktok|"
    r"figma|notion|github|amazon|airbnb|netflix|youtube|wechat|telegram|bitcoin|"
    r"google ads|google trends|google search console|webrtc|react|python|android|ios)(?![a-z])")

_DEMAND = re.compile(
    r"求购|求推荐|在找|寻找|求助|招募|招聘|外包|预算|愿意.{0,8}(?:付|买)|有偿|付费需求|"
    r"有没有.{0,20}(?:工具|插件|服务|软件|方案|可以帮)|谁能帮|需要一个|急需|"
    r"\b(?:hiring|looking for|budget|willing to pay|would pay|can pay|need an?|"
    r"does anyone know|seeking|freelanc(?:e|er)|paid gig)\b", re.I)
_ACTION = re.compile(
    r"(?<!申)请(?:在|把|将|你|大家|各位|务必|记得|确认|联系|发送|回复|提供|提交|更新|安排|报名|"
    r"今晚|明晚|周[一二三四五六日]|上午|下午|本周|下周|最晚|务必|及时|"
    r"转发|填写|查收|完成|核对|注意|尽快|今天|明天|于|帮|发|交|跟进|处理|到|补充|查阅|告知|提醒|签)"
    r"|记得|别忘|需要你|待办|截止|截至.{0,10}前|等你.{0,8}(?:回复|确认|报价)|"
    r"\b(?:to-?do|action required|please|can you|could you|reminder|due by|"
    r"deadline|don't forget|remember to|confirm by|rsvp)\b", re.I)
_CHATTER = re.compile(r"^(?:ok(?:ay)?|yes|no|thank(?:s| you)|hi|hello|收到|好的?|明白|赞|同意|"
                      r"谢谢|哈哈+|\+1|早上好|晚安|没问题)[.。 !！~～]*$", re.I)
_FOLLOWUP = re.compile(r"^(?:这批图|这个插件|这个方案|这个版本|上面那个|刚才提到的|"
                       r"these images\b|that plugin\b|this version\b|that proposal\b)", re.I)


def _fold(text):
    """Match full-width and mixed Chinese/Latin spellings, not raw byte forms."""
    folded = " ".join(normalize("NFKC", text).casefold().split())
    return _BRIDGE.sub("", folded)


def _terms(values):
    # Escaping keeps punctuation literal and rules out user-provided regexes.
    result = {}
    for value in values:
        word = _fold(value)
        if word and word not in result:
            left = r"(?<![a-z0-9])" if word[0].isascii() and word[0].isalnum() else ""
            right = r"(?![a-z0-9])" if word[-1].isascii() and word[-1].isalnum() else ""
            result[word] = (value.strip(), re.compile(left + re.escape(word) + right))
    return result


def _clip(text, limit):
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _identity(label, body, hits):
    """A single deterministic bucket per message. No pairwise comparisons."""
    if label:
        return "label:" + _fold(label)
    short = body[:600]
    tag = _TAG.search(short)
    if tag:
        return "tag:" + tag[1]
    for name, rule in _ANCHORS:
        if rule.search(short):
            return "anchor:" + name
    brand = _BRAND.search(short)
    if brand:
        return "anchor:" + brand[1]
    if hits:
        return "word:" + min(hits, key=lambda hit: (-len(hit), hit))
    for word in _WORD.findall(short):
        if word not in _GENERIC:
            return "word:" + word
    # Short Chinese subject at the beginning of an unlabelled message.
    phrase = re.match(r"(?:关于|有谁知道|有没有|今天|昨天|明天|提醒一下)?([" + _CJK + r"]{4})", short)
    if phrase:
        return "word:" + phrase[1]
    return "exact:" + body


def _headline(label, body, group):
    """Prefer a short verbatim clause over repeating a whole message twice."""
    if label.strip():
        return _clip(label.strip(), 48)
    clause = re.split(r"[。，！？；,!?;]|\.\s", body, maxsplit=1)[0].strip()
    if 6 <= len(clause) <= 48 and len(body) > len(clause) + 1:
        return clause
    if _ACTION.search(body):
        return _clip(group, 32) + " · 待办提醒"
    if _DEMAND.search(body):
        return _clip(group, 32) + " · 需求线索"
    return _clip(body, 48)


def _summary(entries):
    """Pick at most two distinct extracts, favouring different groups."""
    # Each item holds the earliest occurrence of a distinct message body.
    choices = list(entries.values())
    useful = [e for e in choices if len(e[1]) >= 9 and not _CHATTER.fullmatch(e[1])]
    if not useful:
        useful = choices
    first = useful[0]
    second = next((e for e in useful if e[0] != first[0] and e[1] != first[1]), None)
    if second is None:
        second = next((e for e in useful if e[1] != first[1]), None)
    return " ".join(e[1] for e in (first, second) if e)


def _topic(uid, records, hits):
    """Materialise evidence only for current, followed, or matched topics."""
    days = {}
    last_day = records[-1][0]["at"][:10]
    groups = {}
    kind = "news"
    title = ""
    for message, label, body, normal in records:
        date = message["at"][:10]
        if date not in days:
            days[date] = {"ids": [], "extracts": {}}
        entry = days[date]
        entry["ids"].append(message["id"])
        entry["extracts"].setdefault(normal, (message["group"], _clip(body, 96)))
        if date == last_day:
            title = title or _headline(label, body, message["group"])
            groups[message["group"]] = None
            if _DEMAND.search(message["text"]):
                kind = "opportunity"
            elif kind == "news" and _ACTION.search(body):
                kind = "action"

    history, previous = [], set()
    for date, entry in days.items():
        extracts = entry["extracts"]
        # Prefer genuinely new lines over copies of earlier days' messages.
        fresh = {k: v for k, v in extracts.items() if k not in previous}
        summary = _summary(fresh or extracts)
        if not fresh:
            summary = "与往日同文 · " + summary
        elif date == last_day and previous and kind == "news":
            kind = "update"
        previous.update(extracts)
        history.append(dict(date=date, ids=entry["ids"], summary=summary))

    return dict(id=uid, title=title, kind=kind, summary=history[-1]["summary"],
                history=history, groups=list(groups), ids=history[-1]["ids"],
                hits=hits, unique=len(days[last_day]["extracts"]))


def build(messages, day, prefs):
    """Build a selected local ISO day, retaining earlier evidence in histories.

    Counts describe coverage. Exclusions suppress extracts, tasks, and evidence,
    not the number of messages imported. Completed tasks stay visible so the
    client can toggle them by source ID using prefs.done. Dormant topics are
    followed or keyword-matched topics with no evidence on the selected day.
    """
    keywords = _terms(prefs.get("keywords", []))
    exclude = _terms(prefs.get("exclude", []))
    following = set(prefs.get("following", []))
    counts, hourly = Counter(), [0] * 24
    tasks, seen, actions = [], set(), set()
    important = []
    group_counts, group_titles, recent = defaultdict(Counter), {}, {}
    by_key, matched = defaultdict(list), defaultdict(set)
    records = sorted((m for m in messages if m["at"][:10] <= day), key=lambda m: (m["at"], m["id"]))

    for m in records:
        mid, group, at = m["id"], m["group"], m["at"]
        if mid in seen:
            continue
        seen.add(mid)
        date = at[:10]
        if date == day:
            counts[group] += 1
            hourly[int(at[11:13])] += 1

        text = _FORWARD.sub("", m["text"].strip(), count=1)
        folded = _fold(text)
        if not folded or any(p.search(folded) for _, p in exclude.values()):
            continue
        # Scan each eligible source once, independently of topic ranking,
        # duplicate wording in other groups and the model's sample limit.
        if date == day:
            kinds = classify(text)
            if kinds:
                important.append(dict(id=mid, kinds=kinds))
        hits = [term for term, (_, p) in keywords.items() if p.search(folded)]
        label = _LABEL.match(text)
        title, body = label.groups() if label else ("", text)
        body = " ".join(body.split())
        if not body:
            continue
        normal = _fold(body) if label else folded
        key = _identity(title, normal, hits)
        # A short explicit continuation can refer to a preceding named topic.
        # Never carry this inference across a group, day, or intervening subject.
        minute = int(at[11:13]) * 60 + int(at[14:16])
        if not hits and key.startswith(("word:", "exact:")) and _FOLLOWUP.search(body) and group in recent:
            prev_date, prev_minute, prev_key = recent[group]
            if prev_date == date and minute - prev_minute <= 15:
                key = prev_key
        if key.startswith(("label:", "anchor:", "tag:")):
            recent[group] = (date, minute, key)
        else:
            recent.pop(group, None)
        by_key[key].append((m, title, body, normal))
        if hits:
            matched[key].update(hits)
        if date != day:
            continue

        group_counts[group][key] += 1
        group_titles.setdefault((group, key), _clip(title.strip() or body.rstrip("。！？!?.") or body, 48))
        if _ACTION.search(body) and (key, normal) not in actions:
            tasks.append(dict(id=mid, text=_clip(body, 128), group=group, at=at))
            actions.add((key, normal))

    topics, dormant, latest = [], [], {}
    for key, entries in by_key.items():
        at = entries[-1][0]["at"]
        current = at[:10] == day
        if not current and not following and key not in matched:
            continue
        uid = "t_" + sha256(key.encode()).hexdigest()[:20]
        if not current and uid not in following and key not in matched:
            continue
        latest[uid] = at
        words = matched.get(key, ())
        hits = [raw for k, (raw, _) in keywords.items() if k in words]
        (topics if current else dormant).append(_topic(uid, entries, hits))

    def rank(item):
        return (item["id"] in following, bool(item["hits"]), len(item["groups"]),
                item["unique"], latest[item["id"]])

    groups = []
    for name, count in counts.most_common():
        titles = [group_titles[name, key] for key, _ in group_counts[name].most_common(2)]
        groups.append(dict(name=name, count=count, summary="、".join(titles) or "已按偏好过滤"))
    topics.sort(key=rank, reverse=True)
    dormant.sort(key=lambda item: latest[item["id"]], reverse=True)
    brief = dict(topics=topics, dormant=dormant, tasks=tasks, groups=groups, hourly=hourly, count=sum(hourly))
    if important:
        brief["important"] = important
    return brief
