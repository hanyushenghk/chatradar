"""AC-17 · opt-in synthetic load. From chatradar/: python3 -B tests/corpus_load.py"""
import base64
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server
from product_baseline import baseline

OUT = ROOT / ".test-artifacts" / "wa-lab" / "load.json"
NOW = datetime(2026, 12, 23, 9)
DAYS = [(NOW - timedelta(days=n)).date().isoformat() for n in range(100, 0, -1)]
GROUPS = [f"qa17-{i:02d}" for i in range(20)]
PER_DAY = 50
TOTAL = 100_000
DAILY_COUNT = 1_000


def file_item(name, data):
    return dict(name=name, data=base64.b64encode(data).decode("ascii"))


def make_files():
    files = []
    for i, group in enumerate(GROUPS):
        zipped = i % 2 == 1
        lines = []
        for day in DAYS:
            for n in range(PER_DAY):
                # Same content in different groups must remain distinct evidence.
                stamp = f"{day}, {n % 24:02d}:{n:02d}"
                head = f"[{stamp}:00] " if zipped else f"{stamp} - "
                lines.append(f"{head}QA{n % 7}: [batch-{n % 5}] status {n}")
        raw = "\n".join(lines).encode()
        if zipped:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("_chat.txt", raw)
            raw = buffer.getvalue()
        files.append(file_item("WhatsApp Chat with " + group + (".zip" if zipped else ".txt"), raw))
    return files


def import_stats(store, files):
    response = store.add("personal", files)
    results = response["results"]
    return dict(files=len(results), date=response["date"],
                errors=sum(bool(row["error"]) for row in results),
                **{key: sum(row[key] for row in results) for key in ("added", "duplicates", "skipped")})


def restart_stats(store):
    state = store.state("personal")
    msgs, brief = state["messages"], state["brief"]
    counts = Counter((m["group"], m["at"][:10]) for m in msgs)
    day_ids = {m["id"] for m in msgs if m["at"][:10] == DAYS[-1]}
    refs = [mid for t in brief["topics"] for mid in t["ids"]]
    return dict(stored=len(msgs), unique=len({m["id"] for m in msgs}),
                dates=len(state["dates"]), latest=state["date"],
                balanced=counts == {(g, d): PER_DAY for g in GROUPS for d in DAYS},
                groups=len(brief["groups"]), daily=brief["count"], hourly=sum(brief["hourly"]),
                topics=len(brief["topics"]), references=len(refs), exact_refs=set(refs) == day_ids)


def overflow_stats(store, files):
    path = store.root / "personal.json"
    before = sha256(path.read_bytes()).digest()
    line = b"2026-12-22, 12:00 - QA: overflow\n"
    extra = file_item("qa17-extra.txt", line)
    batch_rejected = False
    try:
        store.add("personal", files + [extra])
    except server.Invalid as exc:
        batch_rejected = "20" in str(exc)
    single = file_item("qa17-single.txt", line * 50_001)
    # Each limit must trigger its own error, not an unrelated parser rejection.
    row, many = store.add("personal", [extra, single])["results"]
    return dict(batch21=batch_rejected, record100001="10 万" in row["error"],
                single50001="5 万" in many["error"], added=row["added"] + many["added"],
                unchanged=before == sha256(path.read_bytes()).digest())


def daily_stats(store):
    store.preferences("personal", {"schedule": True, "autoDigest": False})
    store.tick()
    # Read back the persisted snapshot after a scheduler retry.
    data = json.loads((store.root / "personal.json").read_bytes())
    report = data["reports"][0] if data["reports"] else {}
    return dict(stored=len(data["messages"]), reports=len(data["reports"]),
                date=report.get("date"), count=report.get("count"),
                topics=len(report.get("topics", [])), extracts=len(report.get("extracts", [])))


def main():
    revision = baseline()
    start = perf_counter()
    stages = {}

    def check(name, expected, operation):
        then = perf_counter()
        actual = operation()
        stages[name] = dict(seconds=round(perf_counter() - then, 4),
                            expected=expected, actual=actual, passed=actual == expected)
        print(name, json.dumps(stages[name]), flush=True)

    with tempfile.TemporaryDirectory(prefix="qa17-load-") as root, patch.dict(os.environ, {}, clear=True):
        store = server.Store(root, lambda: NOW)
        files = make_files()
        generated = round(perf_counter() - start, 4)
        batch = dict(files=20, errors=0, date=DAYS[-1], skipped=0)
        check("import", dict(batch, added=TOTAL, duplicates=0), lambda: import_stats(store, files))
        check("replay", dict(batch, added=0, duplicates=TOTAL), lambda: import_stats(store, files))
        store = server.Store(root, lambda: NOW)
        check("restart", dict(stored=TOTAL, unique=TOTAL, dates=100, latest=DAYS[-1],
                              balanced=True, groups=20, daily=DAILY_COUNT, hourly=DAILY_COUNT,
                              topics=5, references=DAILY_COUNT, exact_refs=True),
              lambda: restart_stats(store))
        check("overflow", dict(batch21=True, record100001=True, single50001=True,
                               added=0, unchanged=True), lambda: overflow_stats(store, files))
        check("daily", dict(stored=TOTAL, reports=1, date=DAYS[-1], count=DAILY_COUNT,
                            topics=5, extracts=5), lambda: daily_stats(store))
    result = dict(ac="AC-17", baseline=revision, synthetic=True, scope="local Store",
                  python=sys.version.split()[0], groups=20, days=100, messages=TOTAL,
                  txt=10, zip=10, generated_seconds=generated, stages=stages,
                  seconds=round(perf_counter() - start, 4), passed=all(x["passed"] for x in stages.values()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("AC-17", result["passed"], result["seconds"], "seconds")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
