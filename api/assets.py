"""Public browser assets and the fixed, fictional example only."""
import re

from src.contracts import ROOT


def web_assets():
    # Like admissions/ui, publish only top-level scripts and styles with simple names.
    assets = {"index.html": "text/html", "progress.html": "text/html", "favicon.svg": "image/svg+xml"}
    for file in (ROOT / "web").iterdir():
        if re.fullmatch(r"[a-z0-9-]+\.(js|css)", file.name) and file.is_file() and not file.is_symlink():
            assets[file.name] = "text/javascript" if file.suffix == ".js" else "text/css"
    return assets


WEB = web_assets()


def lookup(path):
    if path == "/sample.zip":
        file, mime = ROOT / "examples" / "跨境采购群示例.zip", "application/zip"
    else:
        name = "index.html" if path == "/" else path[1:]
        if name not in WEB:
            return None
        file, mime = ROOT / "web" / name, WEB[name]
    if file.parent.is_symlink() or file.is_symlink() or not file.is_file():
        return None
    return file, mime
