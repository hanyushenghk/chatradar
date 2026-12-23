"""AC-20. Source-level, daily, and date-compatibility checks for public export examples.
Only counts are kept. No exports are executed, uploaded, or read from user storage.
"""
import io
import json
import os
from collections import Counter, defaultdict
from datetime import datetime
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
import zipfile
import re

from corpus_fetch import ARCHIVES, ROOT, hash256
from corpus_load import baseline, file_item
import digest
import engine
import importer
import local_qwen
import server

COUNTS = {"lorem-2000.txt":2000, "lorem-merge-part1.txt":300, "lorem-merge-part2.txt":300,
          "lorem.txt":500, "pokemon.txt":20, "ExampleChat.txt":4547, "sample.txt":9}
DATE = re.compile(r"^[\s\u200e\u200f\ufeff]*\[?\d{1,4}[./-]\d{1,2}[./-]\d{1,4}[, ]+\d+:\d+")
FORMATS = {
    "lorem-2000.txt":"[%Y-%m-%d %H:%M]",
    "lorem-merge-part1.txt":"%Y-%m-%d, %H:%M -",
    "lorem-merge-part2.txt":"%Y-%m-%d, %H:%M -",
    "lorem.txt":"[%d-%m-%y %H:%M:%S]",
    "pokemon.txt":"%d.%m.%Y, %H:%M -",
    "ExampleChat.txt":"[%d.%m.%y, %H:%M:%S]",
    "sample.txt":"%d/%m/%Y, %H:%M -",
}


def read_archives():
    result = {}
    for repo in ("whatstk", "rwhatsapp"):
        raw = (ROOT / (repo+".zip")).read_bytes()
        assert hash256(raw) == ARCHIVES[repo][2]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for name in z.namelist():
                inner = name.split("/", 1)[-1]
                if (inner.startswith("chats/whatsapp/") and inner.endswith(".txt")) or inner in (
                    "ExampleChat.txt","inst/extdata/sample.txt","inst/extdata/sample.zip",
                    "whatstk/whatsapp/assets/header_format_support.json"):
                    assert z.getinfo(name).file_size <= 500_000
                    result[inner.rsplit("/",1)[-1]] = z.read(name)
    return result


def calendar(fmt, lines):
    # Independent reference for this fixed corpus, not the application's date heuristic.
    width = len(datetime(2024,12,27,12,15,42).strftime(fmt))
    result=Counter()
    for line in lines:
        if DATE.match(line):
            text=line.lstrip(" \u200e\u200f\ufeff")
            result[datetime.strptime(text[:width],fmt).isoformat()]+=1
    return result


def probe_dates(templates):
    # Treat the 96 templates as patterns; vary year length independently.
    # Two days including >12 make ordinary day/month order unambiguous.
    dts=[datetime(2026,7,15,21,45),datetime(2026,11,3,10,3)]
    results=defaultdict(Counter)
    for entry in templates:
        template=entry["format"].replace("%name","QA")
        for year in ("%Y","%y"):
            fmt=template.replace("%y",year)
            style="".join(s for s in re.findall(r"%([ydm])",template))
            group=("4digit_" if year=="%Y" else "2digit_")+style
            raw="\n".join(d.strftime(fmt)+" QA" for d in dts).encode()
            try:
                res=importer.parse_file("probe.txt",raw)
                actual=[m["at"] for m in res["messages"]]
                if actual==[d.isoformat() for d in dts]: category="exact"
                elif len(actual)!=len(dts): category="partial"
                else: category="wrong"
            except ValueError:
                category="rejected"
            results[group][category]+=1
    return dict(results)


def test_public(store, files):
    items=[]
    per_file={}
    for n,count in COUNTS.items():
        raw=files[n]
        source=calendar(FORMATS[n],raw.decode("utf8").splitlines())
        assert sum(source.values())==count, n
        rows=importer.parse_file(n,raw)
        stamps=Counter(m["at"] for m in rows["messages"])
        assert not stamps-source, n
        size=len(rows["messages"])
        assert size+rows["skipped"]==count
        items.append(file_item(n,raw))
        per_file[n]=dict(headers=count,added=size,skipped=rows["skipped"],
                         multiline=sum("\n" in m["text"] for m in rows["messages"]),
                         warnings=len(rows["warnings"]))
    def add(inputs):
        result=store.add("personal",inputs)["results"]
        assert not any(r["error"] for r in result)
        return {k:sum(r[k] for r in result) for k in ("added","duplicates","skipped")}
    first=add(items)
    again=add(items)
    extra=add([file_item("sample.zip",files["sample.zip"])])
    assert first["added"]==sum(d["added"] for d in per_file.values())
    assert again["added"]==0 and again["duplicates"]==first["added"]
    assert extra["added"]==0 and extra["duplicates"]==per_file["sample.txt"]["added"]
    return dict(inputs=per_file,raw_headers=sum(COUNTS.values()),first=first,replay=again,
                same_chat_in_zip=extra)


def daily_checks(store):
    state=store.state("personal")
    days=defaultdict(list)
    for m in state["messages"]:
        days[m["at"][:10]].append(m)
    all_refs=set()
    daily_topics=0
    for day, rows in days.items():
        brief=engine.build(rows, day, state["prefs"])
        assert brief["count"]==sum(brief["hourly"])==len(rows)
        day_ids=set(m["id"] for m in rows)
        refs=[ref for t in brief["topics"] for ref in t["ids"]]
        assert set(refs)<=day_ids and len(refs)==len(set(refs))
        all_refs.update(refs)
        daily_topics+=len(brief["topics"])
    assert len(all_refs)==len(state["messages"])
    return dict(days=len(days),references=len(all_refs),topics=daily_topics,groups=len(
        set(m["group"] for m in state["messages"])))


def ai_checks(store):
    # Never fall through to a remote or different provider.
    assert digest._backend() is local_qwen and local_qwen.status()["ready"]
    by_day=Counter(m["at"][:10] for m in store.state("personal")["messages"] if m["group"]=="ExampleChat")
    runs=[]
    for day, _ in by_day.most_common(10):
        state=store.state("personal",day)
        legal=set(m["id"] for m in state["messages"] if m["at"][:10]==day)
        start=perf_counter()
        result=digest.generate(state)
        refs=result["ids"]
        assert 1<=len(refs)<=12 and len(set(refs))==len(refs) and set(refs)<=legal
        assert result["summary"].strip()
        groups=digest._choose(state)[0]
        extracts=len(groups) if result["mode"]=="extract" else result["summary"].count("原文摘录 · ")
        runs.append(dict(mode=result["mode"], messages=len(legal), evidence=len(refs), batches=len(groups),
                         fallback_batches=extracts,seconds=round(perf_counter()-start,3)))
        print("day",len(runs),runs[-1],flush=True)
    return runs


def main():
    files=read_archives()
    result=dict(ac="AC-20",baseline=baseline(),formats=probe_dates(json.loads(files["header_format_support.json"])))
    path=ROOT.parent/"public.json"
    with TemporaryDirectory(prefix="corpus-public-") as tmp,patch.dict(os.environ,{},clear=True):
        store=server.Store(tmp)
        result.update(test_public(store,files))
        result["daily"]=daily_checks(server.Store(tmp))
        print(json.dumps(result),flush=True)
        result["ai"]=ai_checks(store)
    path.write_text(json.dumps(result,indent=2)+"\n", encoding="utf8")


if __name__=="__main__":
    main()
