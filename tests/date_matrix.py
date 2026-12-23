"""Exercise the actual date preview and strict import logic using 96 public WhatsApp templates."""
from collections import Counter,defaultdict
from datetime import datetime
import json
import re
from pathlib import Path
from corpus_public import read_archives
import server

def main():
    dts=[datetime(2026,7,15,21,45),datetime(2026,11,3,10,3)]
    templates=json.loads(read_archives()["header_format_support.json"])
    assert len(templates)==96
    stats=defaultdict(Counter)
    for t in templates:
        pattern=t["format"].replace("%name","QA")
        style="".join(re.findall(r"%([ymd])",pattern))
        for year in ("%Y","%y"):
            template=pattern.replace("%y",year)
            key=("4" if year=="%Y" else "2")+"digit_"+style
            raw="\n".join(d.strftime(template)+" Test" for d in dts).encode()
            item=dict(name="case.txt",data=raw)
            info,=server.preview("personal",[item])["results"]
            assert not info.get("error"),(template,info)
            if info["ambiguous"]:
                assert style in {v["value"] for v in info["options"]}, (template,info)
                refused,=server.prepare([item])
                assert refused[0]["error"] and not refused[1],(template,refused)
                item["order"]=style
            result,=server.prepare([item])
            assert not result[0]["error"],(template,result[0]["error"])
            actual=[m["at"] for m in result[1]]
            assert actual==[d.isoformat() for d in dts],(template,info,actual)
            stats[key]["confirmed" if info["ambiguous"] else "auto"]+=1
    print(json.dumps(stats,indent=2))
    assert sum(sum(counts.values()) for counts in stats.values())==192
    path=Path(__file__).resolve().parents[1]/'.test-artifacts'/'v3'/'matrix.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(stats,indent=2)+'\n')

if __name__=="__main__":
    main()
