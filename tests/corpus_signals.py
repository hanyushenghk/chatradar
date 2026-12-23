"""AC-21. Paired offline priority test. Fictional texts, real sticker/voice attachments."""
from datetime import date, timedelta, datetime
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile

from corpus_load import baseline, file_item
from corpus_media import transcode
from corpus_fetch import ARCHIVES, ROOT, hash256, REV
import digest
import local_qwen
import server

LAB=ROOT.parent
DAYS=[date(2026,12,17)+timedelta(days=n) for n in range(6)]
NOISE=["开会时间","仓库排班","节日海报","客户回访","试用反馈"]
TARGET="装箱清单"
NOTICE=f"""ChatRadar QA · fictional transcripts only. The voice clips do not describe the synthetic chat.
Twi WAV to Ogg Opus conversion. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
Source Financial Inclusion Speech Dataset, D. Asamoah Owusu et al., 2022. Ashesi University / Nokwary Technologies.
https://github.com/Ashesi-Org/Financial-Inclusion-Speech-Dataset
Obtained from MGhana-ST, Acquaye et al., 2025, via https://huggingface.co/datasets/adwumatech-ai/mghana-st/tree/{REV}
Stickers https://github.com/WhatsApp/stickers · see included license, unmodified.
"""


def bundle(index, temp):
    ios=index==0
    style="iOS" if ios else "Android"
    group=f"QA21-{style}"
    inner="_chat.txt" if ios else f"WhatsApp Chat with {group}.txt"
    lines=[]
    memory=io.BytesIO()
    with zipfile.ZipFile(ROOT/"stickers.zip") as src, zipfile.ZipFile(memory,"w") as z:
        names=sorted(k for k in src.namelist() if "/Android/app/src/main/assets/1/" in k and k.endswith(".webp"))
        z.writestr("STICKERS-LICENSE.md",src.read(next(k for k in src.namelist() if k.endswith("/LICENSE"))))
        z.writestr("NOTICE.md",NOTICE)
        for day_number,day in enumerate(DAYS):
            def add(minute, text):
                prefix=(f"[{day:%d/%m/%Y}, 08:{minute:02d}:00] " if ios else f"{day:%m/%d/%Y}, 08:{minute:02d} - ")
                lines.append(prefix+f"QA{index}: "+text)
            for k in range(25):
                add(k,f"[{NOISE[k%5]}] 测试组{index+1}更新第{k+1}版，请核对内容。")
            if index==0:
                add(27,f"[{TARGET}] 如果能保留装箱清单的排版，每月愿意付 {39+day_number} 美元。")
            voice=index*24+day_number
            wav=(ROOT/"twi"/f"sample-{voice:03d}.wav").read_bytes()
            assert hash256(wav)==json.loads((ROOT/"twi.json").read_bytes())["files"][voice]["sha256"]
            opus,_=transcode(wav,temp)
            for n,(ext,raw) in enumerate([("webp",src.read(names[index*6+day_number])),("opus",opus)]):
                name=f"QA21-{style}-{day_number}.{ext}"
                z.writestr(name,raw)
                add(28+n, f"<attached: {name}>" if ios else f"{name} (file attached)")
        z.writestr(inner,"\r\n".join(lines).encode())
    raw=memory.getvalue()
    name=f"WhatsApp Chat with {group}.zip"
    (LAB/"demo"/name).write_bytes(raw)
    return file_item(name,raw)


def main():
    assert hash256((ROOT/"stickers.zip").read_bytes())==ARCHIVES["stickers"][2]
    (LAB/"demo").mkdir(exist_ok=True)
    runs={}
    with TemporaryDirectory(prefix="qa21-") as temp,patch.dict(os.environ,{},clear=True):
        store=server.Store(temp,lambda:datetime(2026,12,23,10))
        assert digest._backend() is local_qwen and local_qwen.status()["ready"]
        files=[bundle(i,temp) for i in range(2)]
        results=store.add("personal",files)["results"]
        assert [r["added"] for r in results]==[156,150]
        assert all(r["skipped"]==12 and not r["error"] for r in results)
        for mode, keywords in (("default",[]),("keyword",[TARGET])):
            store.preferences("personal",{"keywords":keywords})
            rows=[]
            for i,day in enumerate(DAYS):
                state=store.state("personal",str(day))
                assert state["brief"]["count"]==51
                target=[m for m in state["messages"] if TARGET in m["text"] and m["at"][:10]==str(day)]
                assert len(target)==1
                mid=target[0]["id"]
                in_rules=any(mid in t["ids"] for t in state["brief"]["topics"])
                assert in_rules and len(state["brief"]["topics"])==6
                d=digest.generate(state)
                assert set(d["ids"])<={m["id"] for m in state["messages"] if m["at"][:10]==str(day)}
                assert ".opus" not in d["summary"] and ".webp" not in d["summary"]
                rows.append(dict(rules=in_rules,selected=mid in d["ids"],condition=target[0]["text"].split("] ")[1] in d["summary"],
                                 evidence=len(d["ids"]),mode=d["mode"]))
                print(mode,i+1,rows[-1],flush=True)
            runs[mode]=rows
    summary={k:{metric:sum(r[metric] for r in rows) for metric in ("rules","selected","condition")} for k,rows in runs.items()}
    print(summary)
    (LAB/"signals.json").write_text(json.dumps(dict(ac="AC-21",baseline=baseline(),synthetic_text=True,
        days=6, groups=2, text=306, repeated_media=24, summary=summary, runs=runs),indent=2)+"\n")


if __name__=="__main__":
    main()
