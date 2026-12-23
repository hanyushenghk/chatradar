"""Read-only API projection from a private, disposable snapshot."""

from datetime import date

import ai
import engine

from .contracts import Invalid, require
from .domain import messages_for


def workspace(space, data, today, day, configured):
    """Strip private job records and attachment metadata from the response."""
    messages = messages_for(space, data, today)
    dates = sorted({m["at"][:10] for m in messages}, reverse=True)
    if day is None:
        day = dates[0] if dates else str(today)
    try:
        require(str(date.fromisoformat(day)) == day, "日期无效")
    except (TypeError, ValueError):
        raise Invalid("日期无效") from None
    visible = [m for m in messages if m["at"][:10] <= day]
    for m in visible:
        if m.get("parts"):
            m["mediaKinds"] = sorted({part["kind"] for part in m.pop("parts")})
            m.pop("caption", None)
    brief = engine.build(visible, day, data["prefs"])
    return dict(space=space, today=str(today), date=day, dates=dates, messages=visible,
                brief=brief, prefs=data["prefs"], lastImport=data["lastImport"],
                intake=dict(configured=space == "personal" and configured,
                            enabled=data["prefs"]["receive"], lastAt=data.get("lastAt")),
                demoActive=space == "demo" and data.get("demoDate") == str(today),
                reportDates=[r["date"] for r in data["reports"]],
                reports=[{k: v for k, v in r.items() if k != "_digestJob"}
                         for r in data["reports"] if r["date"] <= day],
                inbox=data["inbox"], aiEnabled=ai.enabled())
