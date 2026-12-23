"""Download pinned public archives for opt-in offline import tests. No third-party code runs."""
import hashlib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".test-artifacts/wa-lab/sources"
SPEECH = "https://huggingface.co/datasets/adwumatech-ai/mghana-st"
REV = "8f3864b80b3b784f8eb0f46340ce873bdb21852f"
TWI_HASH = "99f65bc27a46adad541f3bdab53b54bed698162420acb672e98f34bf40388454"
ARCHIVES = {
    "whatstk": ("lucasrodes/whatstk", "18b6f67fdd5609961ae08a76719617357548ddc9", "d5d2cc84f4235331f86de8d6c7d560bd63e40209b63fc92f8d2c70fc5eade42d"),
    "rwhatsapp": ("JBGruber/rwhatsapp", "0617251a4985a93f4fc2f47feaa8f66310d544d6", "25be7b7dff3eb90694fc19d3a3f81d77142fd5522b5799f67989b127b8b342b0"),
    "stickers": ("WhatsApp/stickers", "37df3eba62e819db8b59a11c987f7e2f259889ad", "8e531e06ba3279d1c5d07732dbea61a3d053ba5c22d76fbd47c8f0d83a5dba94"),
    "digits": ("Jakobovski/free-spoken-digit-dataset", "26eb9aaf76e81b692f806f9140c2d2777410d7a1", "beaca4fb849cad13103b2cffba913b3d7fdb5f15222da4ddd07187b3c38a757a"),
}


def hash256(raw):
    return hashlib.sha256(raw).hexdigest()


def request(url, maximum):
    r = subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
        "-fsSL", "--connect-timeout", "10", "--max-time", "70", "--retry", "1",
        "--max-filesize", str(maximum), url], capture_output=True)
    if r.returncode or not 0 < len(r.stdout) <= maximum:
        raise RuntimeError("Source download incomplete, curl exit %d" % r.returncode)
    return r.stdout


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)


def selected(metadata):
    if metadata["sha"] != REV or metadata["gated"]:
        raise ValueError("Unexpected speech collection version or gated dataset")
    paths=sorted(v["rfilename"] for v in metadata["siblings"])
    for dialect in ("Akuapem", "Asanti"):
        # CC BY 4.0 subsets from the Financial Inclusion Speech Dataset only.
        speakers=set()
        for path in paths:
            match=re.fullmatch(r"mghana_st-(?:asanti|akuapim)-twi-1/audio/(?:part_0/)?"
                +dialect+r"Twi(?:Ma|Fm)[2-6][0-9]-([a-zA-Z0-9]+)-Tmp\d+-[a-zA-Z0-9]+\.wav",path)
            if match and match[1] not in speakers:
                yield path
                speakers.add(match[1])
                if len(speakers)==24:
                    break


def voice(job):
    i, source=job
    dst=ROOT / "twi" / f"sample-{i:03d}.wav"
    data=dst.read_bytes() if dst.exists() else request(f"{SPEECH}/resolve/{REV}/{source}",2_000_000)
    if not (data.startswith(b"RIFF") and data[8:12]==b"WAVE"):
        raise ValueError("Unexpected audio container")
    if not dst.exists():
        save(dst, data)
    return dict(index=i, path_hash=hash256(source.encode()), sha256=hash256(data), size=len(data))


def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,(repo,rev,expected) in ARCHIVES.items():
        dst=ROOT / (name+".zip")
        data=dst.read_bytes() if dst.exists() else request(f"https://codeload.github.com/{repo}/zip/{rev}",40_000_000)
        if hash256(data)!=expected:
            raise ValueError("Unexpected archive: "+name)
        if not dst.exists():
            save(dst,data)
        print(name,len(data),flush=True)
    md=ROOT/"mghana.json"
    if not md.exists():
        save(md,request(f"https://huggingface.co/api/datasets/adwumatech-ai/mghana-st/revision/{REV}",20000000))
    paths=list(selected(json.loads(md.read_text())))
    print("eligible sampling slots",len(paths),flush=True)
    (ROOT/"twi").mkdir(mode=0o700,exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=list(pool.map(voice,enumerate(paths)))
    if len(result)!=48 or hash256("".join(i["sha256"] for i in result).encode())!=TWI_HASH:
        raise ValueError("Unexpected Twi sample set")
    print("voice files",len(result),"unique",len(set(r["sha256"] for r in result)),flush=True)
    save(ROOT/"twi.json",json.dumps(dict(revision=REV,files=result),indent=2).encode())


if __name__=="__main__":
    main()
