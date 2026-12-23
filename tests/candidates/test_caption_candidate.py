"""AC-18 isolated comparison. Run: python3 -B tests/candidates/test_caption_candidate.py

Copies only code, existing test fixtures, and the staged public sticker archive
(if available) into a temporary directory. The patch runs only in that copy.
No package installation, networking, personal messages, or product writes.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent
ARCHIVE_HASH = "8e531e06ba3279d1c5d07732dbea61a3d053ba5c22d76fbd47c8f0d83a5dba94"


def isolated_run():
    root = HERE.parents[1]
    source = root / "importer.py"
    before = source.read_bytes()
    with tempfile.TemporaryDirectory(prefix="qa18-compare-") as d:
        work = Path(d)
        tests = work / "tests"
        tests.mkdir()
        for name in ("server", "importer", "webhook", "engine", "demo", "ai"):
            shutil.copyfile(root / (name + ".py"), work / (name + ".py"))
        (work / "old_importer.py").write_bytes(before)
        for name in ("test_importer.py", "corpus_media.py"):
            shutil.copyfile(root / "tests" / name, tests / name)
        shutil.copyfile(Path(__file__), tests / "test_caption_candidate.py")
        source_zip = root / ".test-artifacts" / "wa-lab" / "sources" / "stickers.zip"
        if source_zip.is_file():
            archive = source_zip.read_bytes()
            if hashlib.sha256(archive).hexdigest() != ARCHIVE_HASH:
                raise ValueError("Unexpected public sticker corpus checksum")
            (work / "stickers.zip").write_bytes(archive)
        diff = (HERE / "attachment-caption.patch").read_bytes()
        # Verify both target paths before invoking the patch utility in the copy.
        expected = [b"diff --git a/importer.py b/importer.py", b"--- a/importer.py", b"+++ b/importer.py"]
        if [s for s in diff.splitlines() if s.startswith((b"diff ", b"--- ", b"+++ "))] != expected:
            raise ValueError("Unexpected candidate patch scope")
        subprocess.run(["/usr/bin/patch", "-f", "-F", "0", "-p1"], cwd=work, input=diff, check=True)
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-v", "-s", "tests"],
                       env={"PATH": os.defpath, "TMPDIR": str(work)}, cwd=work, check=True)
    if source.read_bytes() != before:
        raise RuntimeError("Product importer changed while tests ran")
    print("Unchanged product importer SHA-256:", hashlib.sha256(before).hexdigest())


@unittest.skipUnless((HERE.parent / "old_importer.py").is_file(),
                     "Run this file directly to prepare an isolated temporary copy")
class CaptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global importer, server, old_importer, media
        import importer
        import server
        import old_importer
        import corpus_media as media
        for module in (importer, server, old_importer):
            if Path(module.__file__).resolve().parent != HERE.parent:
                raise RuntimeError("Unexpected module path outside temporary copy")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name)

    def test_captioned_markers_both_dialects_preserve_multiline_body(self):
        caption = "确认样品。\n\n说明里提到 photo.webp\n<attached: quoted.webp>\n这是正文。"
        for style in media.STYLES:
            file = media.archive(style, [("photo.webp", b"placeholder")], "QA18", caption="\n" + caption)
            parsed = importer.parse_file(*file)
            self.assertEqual(parsed["skipped"], 0)
            self.assertEqual([m["text"] for m in parsed["messages"]], [caption])
            self.assertEqual(parsed["messages"][0]["id"], old_importer.parse_file(*file)["messages"][0]["id"])

    def test_ordinary_references_including_inline_marker_are_untouched(self):
        for body in ("photo.webp", "文件 photo.webp\n请确认。", "请看 <attached: photo.webp>。",
                     "photo.webp (file attached) 只是个例子。", "引用如下\nphoto.webp (file attached)"):
            raw = ("[12/22/26, 10:00:00] QA: " + body).encode()
            self.assertEqual(importer.parse_file("QA.txt", raw), old_importer.parse_file("QA.txt", raw))
            self.assertEqual(importer.parse_file("QA.txt", raw)["messages"][0]["text"], body)

    def test_attachments_only_and_mixed_text(self):
        for style in media.STYLES:
            assets = [("sample.webp", b"placeholder"), ("sample.opus", b"placeholder")]
            with self.assertRaisesRegex(ValueError, "未找到有效消息"):
                importer.parse_file(*media.archive(style, assets, "QA18"))
            mixed = media.archive(style, assets, "QA18", texts=["之前", "之后"])
            parsed = importer.parse_file(*mixed)
            self.assertEqual(parsed["skipped"], 2)
            self.assertEqual([m["text"] for m in parsed["messages"]], ["之前", "之后"])

    def test_leading_markers_only(self):
        raw = ("[12/22/26, 10:00:00] QA: \u200e<attached: first.webp>\n\n"
               "\u200esecond.webp (file attached)\n正文\n<attached: quoted.webp>").encode()
        self.assertEqual(importer.parse_file("QA.txt", raw)["messages"][0]["text"],
                         "正文\n<attached: quoted.webp>")

    def test_same_caption_different_files_independent_ids_and_replay(self):
        for style in media.STYLES:
            store = server.Store(self.temp / style, lambda: media.NOW)
            files = [media.archive(style, [(name, b"placeholder")], "QA18", caption="\n相同标题")
                     for name in ("first.webp", "second.webp")]
            old_ids = [old_importer.parse_file(*f)["messages"][0]["id"] for f in files]
            self.assertNotEqual(*old_ids)
            self.assertEqual([r["added"] for r in media.upload(store, files)], [1, 1])
            replay = media.upload(server.Store(store.root, lambda: media.NOW), files)
            self.assertEqual([(r["added"], r["duplicates"]) for r in replay], [(0, 1), (0, 1)])
            rows = store.state("personal")["messages"]
            self.assertEqual([m["id"] for m in rows], old_ids)
            self.assertEqual([m["text"] for m in rows], ["相同标题"] * 2)

    def test_previous_store_replay_no_duplicate_and_no_retroactive_rewrite(self):
        for style in media.STYLES:
            store = server.Store(self.temp / style, lambda: media.NOW)
            file = media.archive(style, [("before.webp", b"placeholder")], "QA18", caption="\n原说明")
            with patch.object(server, "importer", old_importer):
                self.assertEqual(media.upload(store, [file])[0]["added"], 1)
                old_state, old_snapshot = media.report(store)
            self.assertIn("before.webp", old_state["messages"][0]["text"])
            self.assertIn("before.webp", str(old_snapshot))
            reopened = server.Store(store.root, lambda: media.NOW)
            after, = media.upload(reopened, [file])
            self.assertEqual((after["added"], after["duplicates"]), (0, 1))
            state = reopened.state("personal")
            self.assertEqual(state["messages"], old_state["messages"])
            self.assertEqual(state["reports"], [old_snapshot])

    def test_public_stickers_before_after(self):
        archive = HERE.parent / "stickers.zip"
        if not archive.exists():
            self.skipTest("Staged public stickers.zip not present")
        images = []
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if re.fullmatch(r"(?:[^/]+/)?Android/app/src/main/assets/(?:[^/]+/)*[^/]+\.webp", item.filename):
                    data = z.read(item)
                    self.assertEqual((data[:4], data[8:12]), (b"RIFF", b"WEBP"))
                    images.append((f"QA18-{len(images):04d}.webp", data))
        self.assertEqual(len(images), 46)
        for label, selected in (("before", old_importer), ("after", importer)):
            with patch.object(server, "importer", selected):
                for style in media.STYLES:
                    result = media.caption_cases(self.temp / label, style, images)
                    print(label, style, json.dumps(result, sort_keys=True), flush=True)
                    expected = 46 if selected is old_importer else 0
                    self.assertEqual(result, dict(cases=46, retained=46, in_extract=46, missing=0,
                                                  filename_in_message=expected, filename_in_report=expected,
                                                  marker_in_report=expected))


if __name__ == "__main__":
    isolated_run()
