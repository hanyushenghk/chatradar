"""Run /usr/bin/python3 -B scripts/setup_speech.py on an Apple Silicon Mac."""
import hashlib
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import speech


def main():
    if not (platform.system() == "Darwin" and platform.machine() == "arm64" and
            sys.version_info[:2] == (3, 9) and int(platform.mac_ver()[0].split(".")[0]) >= 14):
        raise SystemExit("请使用 Apple Silicon、macOS 14 或更高版本的 /usr/bin/python3 3.9。")
    speech.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path in (speech.DATA.parent, speech.DATA):
        speech._stamp(path)
    with tempfile.TemporaryDirectory(dir=speech.DATA) as tmp:
        stage = Path(tmp)
        if not speech.MODEL.exists():
            model = stage / speech.MODEL.name
            subprocess.run(["/usr/bin/curl", "-q", "-fsSL", "--proto", "=https", "--max-time", "180",
                            "--max-filesize", "190085487", "--retry", "1", "-o", model,
                            "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + model.name],
                           check=True, timeout=380)
            if hashlib.sha256(model.read_bytes()).hexdigest() != speech.MODEL_HASH:
                raise SystemExit("模型校验失败，未安装。")
            model.rename(speech.MODEL)
        if not speech.RUNTIME.exists():
            runtime = stage / "runtime"
            subprocess.run(["/usr/bin/python3", "-B", "-m", "pip", "--isolated",
                            "--disable-pip-version-check", "install", "--target", runtime,
                            "--no-cache-dir", "--no-compile", "--ignore-installed", "--no-deps",
                            "--require-hashes", "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
                            "--retries", "1", "-r", Path(__file__).with_suffix(".txt")], check=True, timeout=180)
            runtime.rename(speech.RUNTIME)
    result = speech.status()
    if not result["ready"]:
        raise SystemExit(result["reason"] + " 既有文件已保留。")
    print(result["provider"], "校验通过")


if __name__ == "__main__":
    main()
