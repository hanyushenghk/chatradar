"""Shared source fingerprint for all corpus runs, independent of working directory."""
from hashlib import sha256
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def product_files():
    paths = list(ROOT.glob("*.py"))
    for directory in ("api", "src", "web", "scripts", "native"):
        paths.extend(file for file in (ROOT / directory).rglob("*")
                     if file.suffix in (".py", ".swift", ".html", ".js", ".mjs", ".svg", ".css", ".txt")
                     and file.name != "progress.html")
    paths.extend(ROOT.glob("*.command"))
    paths.extend(ROOT.glob("examples/*.zip"))
    paths.append(ROOT / "package.json")
    return sorted(paths)


def baseline():
    manifest = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}\n"
                       for p in product_files())
    return sha256(manifest.encode()).hexdigest()[:12]


if __name__ == "__main__":
    print(baseline())
