"""AC-18. From chatradar/: python3 -B tests/corpus_media.py. No network or user inbox.

Use only the pre-staged public corpora. WhatsApp-style message text is
synthetic. This checks handling of attachments, not image or speech analysis.
"""
import base64
from collections import Counter
from datetime import datetime
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import importer
import server
from product_baseline import baseline

LAB = ROOT / ".test-artifacts" / "wa-lab"
NOW = datetime(2026, 12, 23, 10)
LIMIT = 8 * 1024 * 1024
STYLES = ("ios", "android")


def ogg_page(sequence, flags, end, packets):
    """One complete Opus header, tag or audio page for these short mono samples."""
    lacing = bytearray()
    for packet in packets:
        full, last = divmod(len(packet), 255)
        lacing.extend([255] * full + [last])
    header = struct.pack("<4sBBQIIIB", b"OggS", 0, flags, end, 18, sequence, 0, len(lacing))
    page = bytearray(header + lacing + b"".join(packets))
    crc = 0
    for byte in page:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ (0x04C11DB7 if crc & 0x80000000 else 0)) & 0xffffffff
    struct.pack_into("<I", page, 22, crc)
    return bytes(page)


def mux_opus(caf):
    """macOS afconvert can return pck? writing Oggf directly. Copy encoded CAF packets."""
    chunks, pos = {}, 8
    assert caf.startswith(b"caff")
    while pos < len(caf):
        kind, size = struct.unpack_from(">4sQ", caf, pos)
        pos += 12
        chunks[kind] = caf[pos:pos+size]
        pos += size
    rate, codec, _, _, frames, channels, _ = struct.unpack(">d4s5I", chunks[b"desc"])
    assert (rate, codec, frames, channels) == (48000, b"opus", 960, 1)
    table, data = chunks[b"pakt"], chunks[b"data"][4:]
    count, valid, skip, padding = struct.unpack_from(">QQII", table)
    assert valid > 0 and valid + skip + padding == frames * count
    packets, offset, length = [], 0, 0
    for byte in table[24:]:
        length = (length << 7) | (byte & 0x7f)
        if byte < 128:
            packets.append(data[offset:offset+length])
            offset += length
            length = 0
    assert count == len(packets) and all(packets) and offset == len(data)
    head = b"OpusHead" + struct.pack("<BBHIhB", 1, channels, skip, 48000, 0, 0)
    tags = b"OpusTags" + struct.pack("<I4sI", 4, b"QA18", 0)
    pages = [ogg_page(0, 2, 0, [head]), ogg_page(1, 0, 0, [tags])]
    # Keep multi-second clips below the Ogg page limit of 255 lacing entries.
    for i in range(0, count, 25):
        part = packets[i:i+25]
        end = i + len(part)
        final = end == count
        pages.append(ogg_page(len(pages), 4 if final else 0,
                              valid + skip if final else end * frames, part))
    return b"".join(pages)


def verify_ogg(raw):
    assert raw.startswith(b"OggS\x00\x02") and raw[28:36] == b"OpusHead"
    assert b"OpusTags" in raw and raw.count(b"OggS") >= 3


def pcm_seconds(data):
    # The macOS system Python wave module does not accept WAVE_FORMAT_EXTENSIBLE.
    assert data.startswith(b"RIFF") and data[8:16] == b"WAVEfmt "
    fmt, channels, rate, bytes_per_sec, width, bits = struct.unpack_from("<HHIIHH", data, 20)
    assert fmt == 1 or (fmt == 65534 and data[44:46] == b"\x01\x00")
    assert channels == 1 and bits in (16, 32) and width == bits // 8 and bytes_per_sec == rate * width
    pos = 12
    while pos < len(data):
        tag, size = struct.unpack_from("<4sI", data, pos)
        if tag == b"data":
            assert 0 < size <= len(data) - pos - 8
            return size / bytes_per_sec
        pos += 8 + size + size % 2
    raise AssertionError("PCM data missing")


def transcode(raw, temp):
    with tempfile.TemporaryDirectory(dir=temp) as work:
        src, caf, ogg, pcm = [Path(work) / fn for fn in ("in.wav", "out.caf", "out.opus", "test.wav")]
        src.write_bytes(raw)
        subprocess.run(["/usr/bin/afconvert", "-f", "caff", "-d", "opus@48000", src, caf],
                       check=True, timeout=15)
        encoded = mux_opus(caf.read_bytes())
        verify_ogg(encoded)
        ogg.write_bytes(encoded)
        subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@48000", ogg, pcm],
                       check=True, timeout=15)
        delta = abs(pcm_seconds(raw) - pcm_seconds(pcm.read_bytes()))
        assert delta < .04
        return encoded, delta


def read_assets(temp):
    # Do not extract source trees or pass any archive path to the filesystem.
    assets, speakers, cells = [], set(), Counter()
    durations, selected, deltas = [], [], []
    with zipfile.ZipFile(LAB / "sources" / "stickers.zip") as archive:
        for entry in archive.infolist():
            if not re.fullmatch(r"(?:[^/]+/)?Android/app/src/main/assets/(?:[^/]+/)*(?:[^/]+\.webp|cuppy_chime\.opus)", entry.filename):
                continue
            data = archive.read(entry)
            if entry.filename.endswith(".webp"):
                assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
                assets.append(("webp", data))
            else:
                verify_ogg(data)
                assets.append(("chime", data))
    with zipfile.ZipFile(LAB / "sources" / "digits.zip") as archive:
        for entry in archive.infolist():
            match = re.fullmatch(r"(?:[^/]+/)?recordings/(\d)_([A-Za-z]+)_(\d+)\.wav", entry.filename)
            if not match:
                continue
            digit, speaker, take = match.groups()
            speakers.add(speaker)
            data = archive.read(entry)
            assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
            durations.append(pcm_seconds(data))
            assets.append(("wav", data))
            if take == "0":
                cells[digit, speaker] += 1
                selected.append(durations[-1])
                converted, delta = transcode(data, temp)
                deltas.append(delta)
                assets.append(("opus", converted))
    assert len(speakers) == 6 and len(cells) == 60 and set(cells.values()) == {1}
    counts = Counter(kind for kind, _ in assets)
    assert counts == dict(webp=46, chime=1, wav=3000, opus=60), counts
    files = [(f"QA18-{i:04d}." + ("opus" if kind == "chime" else kind), data)
             for i, (kind, data) in enumerate(assets)]
    return files, counts, dict(source="Free Spoken Digit Dataset", original_seconds=round(sum(durations), 4),
                               selected_seconds=round(sum(selected), 4), max_delta_ms=round(max(deltas)*1000, 3))


def twi_cases(temp):
    manifest = json.loads((LAB / "sources" / "twi.json").read_bytes())
    entries = sorted(manifest["files"], key=lambda item: item["index"])
    assert [item["index"] for item in entries] == list(range(48))
    originals, converted, seconds, deltas, failures = [], [], [], [], []
    for entry in entries:
        index = entry["index"]
        stage = "checksum"
        try:
            raw = (LAB / "sources" / "twi" / f"sample-{index:03d}.wav").read_bytes()
            assert len(raw) == entry["size"] and sha256(raw).hexdigest() == entry["sha256"]
            stage = "PCM"
            seconds.append(pcm_seconds(raw))
            originals.append((f"QA18-{index:04d}.wav", raw))
            stage = "encode/mux/decode"
            speech, delta = transcode(raw, temp)
            deltas.append(delta)
            converted.append((f"QA18-{index:04d}.opus", speech))
        except (OSError, AssertionError, subprocess.SubprocessError, struct.error, KeyError) as exc:
            failures.append(dict(index=index, stage=stage, exception=type(exc).__name__))
    result = dict(source="mGhana-ST Twi (public WAV originating from WhatsApp, not original Opus files)",
                  dataset_revision=manifest["revision"], samples=len(entries), failures=failures,
                  validated_wav=len(originals), unique_wav=len({sha256(r).digest() for _, r in originals}),
                  original_seconds=round(sum(seconds), 4), min_seconds=round(min(seconds, default=0), 4),
                  max_seconds=round(max(seconds, default=0), 4), opus_magic_and_decode_ok=len(converted),
                  max_delta_ms=round(max(deltas, default=0)*1000, 3),
                  reuse="Each Ogg Opus is derived from one source WAV. Both formats are tested twice by dialect.")
    for kind, files in (("wav", originals), ("opus", converted)):
        if files:
            root = temp / f"twi-{kind}"
            result[kind] = {style: media_cases(root, style, files) for style in STYLES}
            store = server.Store(root / "direct", lambda: NOW)
            result[kind]["direct_rejected"] = rejected(store, files, "仅支持 TXT 或 ZIP")
            assert not store.state("personal")["messages"]
    return result


def archive(style, assets, group, texts=(), caption=""):
    ios = style == "ios"
    prefix = "[12/22/26, 10:00:00] QA: " if ios else "12/22/26, 10:00 - QA: "
    inner = "_chat.txt" if ios else f"WhatsApp Chat with {group}.txt"
    lines = [prefix + text for text in texts[:1]]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as z:
        for name, data in assets:
            z.writestr(name, data)
            marker = f"<attached: {name}>" if ios else f"{name} (file attached)"
            lines.append(prefix + marker + caption)
        lines.extend(prefix + text for text in texts[1:])
        z.writestr(inner, "\r\n".join(lines).encode("utf-8"))
    return f"WhatsApp Chat with {group}.zip", buffer.getvalue()


def upload(store, files):
    items = [dict(name=name, data=base64.b64encode(raw).decode("ascii")) for name, raw in files]
    return store.add("personal", items)["results"]


def rejected(store, files, expected):
    for name, raw in files:
        try:
            importer.parse_file(name, raw)
        except ValueError as exc:
            assert expected in str(exc), str(exc)
        else:
            raise AssertionError("Parser accepted invalid input")
    for pos in range(0, len(files), 20):
        batch = files[pos:pos+20]
        rows = upload(store, batch)
        assert len(rows) == len(batch)
        assert all(expected in r["error"] and r["added"] == 0 for r in rows), expected
    return len(files)


def report(store):
    store.preferences("personal", {"schedule": True, "autoDigest": False})
    store.tick()
    state = server.Store(store.root, lambda: NOW).state("personal")
    summary, = state["reports"]
    assert summary["date"] == "2026-12-22" and summary["count"] == len(state["messages"])
    return state, summary


def media_cases(temp, style, assets):
    store = server.Store(temp / style, lambda: NOW)
    # Leave headroom for ZIP metadata and TXT. Include every attachment in each dialect.
    batches, batch, size = [], [], 0
    for file in assets:
        if size + len(file[1]) > 6 * 1024**2 or len(batch) == 1000:
            batches.append(batch)
            batch, size = [], 0
        batch.append(file)
        size += len(file[1])
    batches.append(batch)
    stats, expected = Counter(), set()
    for i, part in enumerate(batches):
        group = f"QA18-{style}-{i}"
        only = archive(style, part, group)
        assert len(only[1]) < LIMIT
        stats["media_only_zips_rejected_no_messages"] += rejected(store, [only], "未找到有效消息")
        texts = [f"样本 {i} 确认今日报价。", f"样本 {i} 请在周五前回复。"]
        name, raw = archive(style, part, group, texts)
        assert len(raw) < LIMIT
        parsed = importer.parse_file(name, raw)
        assert parsed["skipped"] == len(part) and not parsed["warnings"]
        assert [(m["group"], m["text"]) for m in parsed["messages"]] == [(group, t) for t in texts]
        expected.update((group, t) for t in texts)
        for replay in (False, True):
            row, = upload(store, [(name, raw)])
            assert not row["error"] and not row["warnings"]
            assert row["skipped"] == len(part)
            assert (row["added"], row["duplicates"]) == ((0, 2) if replay else (2, 0))
            stats["replay_duplicates" if replay else "text_added"] += 2
            stats["replay_added" if replay else "attachments_skipped"] += row["added"] if replay else row["skipped"]
        stats["mixed_zips"] += 1
        stats["largest_zip_bytes"] = max(stats["largest_zip_bytes"], len(raw))
    assert stats["attachments_skipped"] == len(assets)
    state, summary = report(store)
    assert len(state["messages"]) == len(expected)
    assert {(m["group"], m["text"]) for m in state["messages"]} == expected
    assert not re.search(r"QA18-\d{4}\.", json.dumps(summary))
    stats["daily_messages"] = summary["count"]
    if sum(len(data) for _, data in assets[:1100]) > LIMIT:
        oversized = archive(style, assets[:1100], "Oversized", ["This is a valid text message."])
        stats["oversize_bytes"] = len(oversized[1])
        stats["oversize_rejected"] = rejected(store, [oversized], "8 MiB")
    assert state["messages"] == store.state("personal")["messages"]
    return dict(stats)


def caption_cases(temp, style, images):
    # Keep one caption per report, so a top-N summary limit cannot hide a leaked filename.
    counts = dict(cases=0, retained=0, in_extract=0, filename_in_message=0,
                  filename_in_report=0, marker_in_report=0, missing=0)
    for index, asset in enumerate(images):
        name = asset[0]
        caption = "样品已就绪，请在周五前确认。"
        store = server.Store(temp / f"caption-{style}-{index}", lambda: NOW)
        file = archive(style, [asset], "QA18", caption="\n" + caption)
        counts["cases"] += 1
        row, = upload(store, [file])
        if row["error"] or row["added"] != 1:
            counts["missing"] += 1
            continue
        state, summary = report(store)
        text = state["messages"][0]["text"]
        visible = " ".join(summary["topics"] + summary["extracts"])
        counts["retained"] += caption in text
        counts["in_extract"] += caption in " ".join(summary["extracts"])
        counts["filename_in_message"] += name in text
        counts["filename_in_report"] += name in visible
        counts["marker_in_report"] += "attached" in visible
    return counts


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the checks remain enabled")
    result = dict(ac="AC-18", baseline=baseline(), synthetic_chat=True,
                  scope="importer.parse_file, Store.add (base64), scheduled rule reports",
                  sources={n: sha256((LAB / "sources" / n).read_bytes()).hexdigest()
                           for n in ("digits.zip", "stickers.zip")})
    with tempfile.TemporaryDirectory(prefix="qa18-") as work, patch.dict(os.environ, {}, clear=True):
        temp = Path(work)
        assets, counts, result["digits"] = read_assets(temp)
        result["assets"] = counts
        result["conversion"] = dict(method="afconvert Opus in CAF, packet copy to Ogg, afconvert decode",
                                    speakers=6, digits=10, takes_per_cell=1,
                                    opus_magic_and_decode_ok=counts["opus"], duration_error_below_ms=40)
        result["reuse"] = ("60 Opus files are conversions of 60 of the 3000 WAVs. "
                           "Both dialects reuse all assets. Negative cases, captions and replays reuse them again.")
        result["unique_recording_hashes"] = len({sha256(raw).digest() for n, raw in assets if n.endswith(".wav")})
        store = server.Store(temp / "direct", lambda: NOW)
        result["direct_rejected"] = rejected(store, assets, "仅支持 TXT 或 ZIP")
        assert not store.state("personal")["messages"]
        result["formats"] = {s: media_cases(temp, s, assets) for s in STYLES}
        assert all(r["oversize_rejected"] == 1 for r in result["formats"].values())
        images = [item for item in assets if item[0].endswith(".webp")]
        result["captions"] = {s: caption_cases(temp, s, images) for s in STYLES}
        result["twi"] = twi_cases(temp)
    assert baseline() == result["baseline"], "Product changed during test"
    result["limits"] = ["FSDD audio is spoken digits, not WhatsApp voice messages. The sticker chime is not speech.",
                        "TXT-only extraction. No speech transcription, image understanding or real WhatsApp export tested.",
                        "Pure attachment exports have no valid text messages. Files over 8 MiB are unsupported."]
    result["transport_passed"] = not result["twi"]["failures"]
    result["findings"] = []
    if not result["transport_passed"]:
        result["findings"].append("Twi validation or conversion failures")
    for style, row in result["captions"].items():
        if row["retained"] != row["cases"] or row["in_extract"] != row["cases"]:
            result["findings"].append(f"{style}: missing caption in message or extract")
        if row["filename_in_report"] or row["marker_in_report"]:
            result["findings"].append(f"{style}: captioned media exposes filename or marker in daily report")
    result["passed"] = not result["findings"]
    (LAB / "media.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
