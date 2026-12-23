"""Daily snapshots and digest job transitions, independent of file IO and locks."""

from datetime import date, timedelta
import os

import engine

from .contracts import stamp
from .domain import messages_for


def create_due(space, data, now):
    prefs = data["prefs"]
    if not prefs["schedule"]:
        return False
    # Before the chosen delivery time, the latest due edition is the day
    # before yesterday. The edition for yesterday must wait for its time.
    offset = 1 if now.strftime("%H:%M") >= prefs["time"] else 2
    day = str(now.date() - timedelta(days=offset))
    if any(row["date"] >= day for row in data["reports"]):
        return False
    messages = messages_for(space, data, now.date())
    brief = engine.build([m for m in messages if m["at"][:10] <= day], day, prefs)
    report = dict(date=day, created=stamp(now), count=brief["count"],
                  important=brief.get("important", []),
                  topics=[topic["title"] for topic in brief["topics"]],
                  extracts=[topic["summary"] for topic in brief["topics"][:10]])
    if prefs["autoDigest"] and brief["topics"]:
        # Freeze evidence IDs at report creation. Never persist a second copy
        # of the raw messages, and never add late deliveries to an older issue.
        report["digestPending"] = True
        report["_digestJob"] = dict(token=os.urandom(16).hex(),
                                    topics=[t["ids"] for t in brief["topics"]])
    data["reports"] = sorted([report] + data["reports"], key=lambda r: r["date"], reverse=True)[:90]
    return True


def cancel_digest(report, reason):
    report.pop("_digestJob", None)
    report.pop("digestPending", None)
    report["digestError"] = reason


def invalidate_sources(state, existing, revised):
    # A stable message ID can acquire different text. Invalidate its job
    # in the very same write. Even an in-flight result loses its token.
    by_day = {}
    for mid in revised:
        by_day.setdefault(existing[mid]["at"][:10], set()).add(mid)
    for report in state.get("reports", []):
        # Even non-priority rows can occur as neighbors in the source view.
        changes = by_day.get(report["date"])
        if not changes:
            continue
        job = report.get("_digestJob")
        if job and any(changes.intersection(ids) for ids in job["topics"]):
            cancel_digest(report, "原文已补充识别，请查看当日最新简报。")
        report["staleIds"] = sorted(set(report.get("staleIds", [])) | changes)


def generate_digest(space, data, report):
    """Run without the store lock, using the frozen evidence of this issue."""
    job = report["_digestJob"]
    result = None
    failure = "本机摘要生成失败，请检查模型状态。"
    try:
        import digest
        created = date.fromisoformat(report["created"][:10])
        allowed = {mid for ids in job["topics"] for mid in ids}
        messages = [m for m in messages_for(space, data, created) if m["id"] in allowed]
        if messages:
            # Revalidate eligibility even on jobs left by earlier versions.
            visible = engine.build(messages, report["date"], data["prefs"])
            eligible = {mid for topic in visible["topics"] for mid in topic["ids"]}
            if eligible != allowed:
                raise ValueError("本期来源发生变化。")
            state = dict(space=space, date=report["date"], messages=messages,
                         brief={"topics": [{"ids": ids} for ids in job["topics"]],
                                "important": report.get("important", [])})
            result = digest.generate(state)
        else:
            failure = "本期原文已不可用。"
    except Exception:
        # Provider errors may include private data. Never store or log them.
        pass
    return result, failure


def finish_digest(current, token, result, failure):
    """Return True only when the in-flight job still owns this issue."""
    if not current["prefs"]["autoDigest"]:
        return False
    target = next((r for r in current["reports"]
                   if r.get("_digestJob", {}).get("token") == token), None)
    if target is None:
        return False  # Cleared, cancelled or replaced during inference.
    if result is None:
        cancel_digest(target, failure)
    else:
        target.pop("_digestJob")
        target.pop("digestPending")
        target["digest"] = result
    return True
