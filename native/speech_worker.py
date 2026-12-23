"""Isolated process for Core Audio decoding and native Whisper CPU inference."""
import io
from pathlib import Path
import resource
import signal
import subprocess
import sys
import wave

DATA = Path(__file__).resolve().parents[1] / ".local" / "speech"


def decode(source, limit):
    max_size = limit * 32000 + 65536
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (max_size, max_size))
    output = Path("mono.wav")
    result = subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1",
                             source, str(output)], timeout=12, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode == -signal.SIGXFSZ or (output.is_file() and output.stat().st_size >= max_size):
        sys.exit(3)
    if result.returncode:
        sys.exit(2)
    raw = output.read_bytes()
    # macOS adds a channel layout to decoded Opus/AAC. Python 3.9's wave only
    # accepts simple PCM, so normalize the format tag only for PCM subtypes.
    if raw[8:22] == b"WAVEfmt \x28\0\0\0\xfe\xff":
        if raw[44:60] != bytes.fromhex("0100000000001000800000aa00389b71"):
            sys.exit(2)
        raw = raw[:20] + b"\x01\0" + raw[22:]
    with wave.open(io.BytesIO(raw), "rb") as f:
        if f.getframerate() != 16000 or f.getnchannels() != 1 or f.getsampwidth() != 2:
            sys.exit(2)
        if f.getnframes() > limit*16000:
            sys.exit(3)
        pcm = f.readframes(f.getnframes())
        if len(pcm) != f.getnframes()*2:
            sys.exit(2)
        return pcm


def infer(pcm, language):
    # Only the pinned native binding and numpy are loaded. No model downloader.
    sys.path.append(str(DATA / "runtime"))
    import _pywhispercpp as whisper
    import numpy as np

    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32)/32768.0
    if audio.size < 4000 or np.max(np.abs(audio)) < 0.002:
        sys.exit(4)
    config = whisper.whisper_context_default_params()
    config.use_gpu = False
    ctx = whisper.whisper_init_from_file_with_params(str(DATA / "ggml-small-q5_1.bin"), config)
    if ctx is None:
        sys.exit(5)
    try:
        params = whisper.whisper_full_default_params(whisper.whisper_sampling_strategy.WHISPER_SAMPLING_GREEDY)
        params.n_threads = 4
        params.no_context = True
        params.language = language
        params.suppress_nst = True
        params.print_progress = params.print_realtime = params.print_timestamps = False
        if whisper.whisper_full(ctx, params, audio, audio.size):
            sys.exit(5)
        text = " ".join(whisper.whisper_full_get_segment_text(ctx, i).decode().strip()
                        for i in range(whisper.whisper_full_n_segments(ctx)))
        return " ".join(text.split())
    finally:
        whisper.whisper_free(ctx)


if __name__ == "__main__":
    try:
        data = decode(sys.argv[1], int(sys.argv[3]))
    except (OSError, EOFError, wave.Error, subprocess.TimeoutExpired):
        sys.exit(2)
    try:
        print(infer(data, sys.argv[2]))
    except Exception:
        sys.exit(5)
