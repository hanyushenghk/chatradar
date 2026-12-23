"""In-memory importer tests with a deterministic local recognizer."""
import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch

import importer
import recognition


LINE = "[2026-12-22, 09:08:07] Ana: "


def export(body, **files):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("_chat.txt", LINE + body)
        for name, data in files.items():
            z.writestr(name, data)
    return archive.getvalue()


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        self.reads = []
        self.errors = []

    def recognize(self, mid, suffix, read):
        try:
            data = read()
        except ValueError as error:
            self.errors.append(str(error))
            return None
        self.reads.append((mid, suffix, data))
        if suffix in importer.IMAGE_SUFFIXES:
            return "image", " 收据 39 美元 "
        return "audio", " 语音%d " % len(self.reads)

    def row(self, raw):
        return importer.parse_file("订单.zip", raw, recognize=self.recognize)["messages"][0]

    def test_caption_and_original_fingerprint(self):
        body = "<attached: private.OPUS>\n报价\n第二行"
        raw = export(body, **{"private.OPUS": b"voice"})
        plain = importer.parse_file("订单.zip", raw)["messages"][0]
        row = self.row(raw)
        fields = ["订单", "2026-12-22T09:08:07", "Ana", body]
        digest = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
        mid = hashlib.sha256(digest + b"\x001").hexdigest()
        self.assertEqual((plain["id"], row["id"]), (mid, mid))
        self.assertEqual(self.reads, [(mid, ".opus", b"voice")])
        self.assertEqual(plain["text"], "报价\n第二行")
        self.assertEqual(row["caption"], plain["text"])
        self.assertEqual(row["media"], "audio")
        self.assertEqual(row["text"], "报价\n第二行\n语音1")
        self.assertEqual(row["parts"], [{"kind": "audio", "index": 0, "text": "语音1"}])
        self.assertNotIn("private", repr(row))

    def test_multiple_attachments_and_exact_path(self):
        raw = export("\u200e<attached: note.pdf>\n\u200f<附件：a/x.opus>\n"
                     "cafe\u0301.m4a (file attached)\n请确认",
                     **{"a/x.opus": b"one", "b/x.opus": b"unrelated", "media/café.m4a": b"two"})
        row = self.row(raw)
        self.assertEqual([data for _, _, data in self.reads], [b"one", b"two"])
        self.assertEqual([part["index"] for part in row["parts"]], [1, 2])
        self.assertEqual(row["text"], "请确认\n语音1\n语音2")

    def test_missing_explicit_directory_never_falls_back_to_basename(self):
        raw = export("<attached: orders/receipt.jpg>\n请核对", **{"other/receipt.jpg": b"unrelated"})
        row = self.row(raw)
        self.assertEqual(self.reads, [])
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(row["text"], "请核对")
        self.assertNotIn("media", row)

    def test_bare_name_must_be_unique_even_with_a_root_entry(self):
        raw = export("note.opus (file attached)\n请确认",
                     **{"note.opus": b"root", "other/note.opus": b"nested"})
        row = self.row(raw)
        self.assertEqual(self.reads, [])
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(row["text"], "请确认")
        self.assertNotIn("media", row)

    def test_media_only_and_same_second_repeats(self):
        marker = "voice.ogg (file attached)"
        raw = export(marker + "\n" + LINE + marker, **{"voice.ogg": b"voice"})
        with self.assertRaises(ValueError):
            importer.parse_file("订单.zip", raw)
        rows = importer.parse_file("订单.zip", raw, recognize=self.recognize)["messages"]
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertEqual(rows[0]["caption"], "")
        self.assertEqual(rows[0]["text"], "语音1")
        self.assertEqual(rows[0]["id"], self.row(raw)["id"])

    def test_only_complete_leading_markers(self):
        body = "<attached: x.opus> 是示例\n<attached: x.opus>\nx.opus (file attached)"
        row = self.row(export(body, **{"x.opus": b"private"}))
        self.assertEqual(row["text"], body)
        text = (LINE + "<attached: x.opus>\n文字").encode()
        row = importer.parse_file("订单.txt", text, recognize=self.recognize)["messages"][0]
        self.assertEqual(row["text"], "文字")
        self.assertEqual(self.reads, [])

    def test_unavailable_attachment_keeps_caption(self):
        for name, files in (
            ("x.opus", {}),
            ("x.opus", {"a/x.opus": b"x", "b/x.opus": b"y"}),
            ("../x.opus", {"x.opus": b"x"}),
            ("x.opus", {"x.opus": b""}),
            ("x.opus", {"x.opus": b"x" * 300_000}),
        ):
            with self.subTest(name=name, members=list(files)):
                self.errors.clear()
                row = self.row(export("<attached: " + name + ">\n正文", **files))
                self.assertEqual(len(self.errors), 1)
                self.assertEqual(row["text"], "正文")
                self.assertNotIn("media", row)
                self.assertNotIn("x.opus", repr(self.errors))
        self.assertEqual(self.reads, [])

    def test_encrypted_and_unsafe_archive_members(self):
        raw = export("<attached: a.opus>\n正文", **{"a.opus": b"secret"})
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.getinfo("a.opus").flag_bits |= 1
            with self.assertRaises(ValueError):
                importer._Attachments(archive).read("a.opus")
        with self.assertRaises(ValueError):
            self.row(export("正文", **{"../a.opus": b"secret"}))

    def test_cumulative_budget_and_lazy_read(self):
        raw = export("<attached: a.opus>\n<attached: b.opus>\n正文",
                     **{"a.opus": b"one", "b.opus": b"two"})
        with patch.object(importer, "MAX_MEDIA_BYTES", 4):
            row = self.row(raw)
        self.assertEqual(row["text"], "正文\n语音1")
        self.assertEqual(len(self.errors), 1)
        with patch.object(importer._Attachments, "read", side_effect=AssertionError):
            for callback in (None, lambda *_: None):
                row = importer.parse_file("订单.zip", raw, recognize=callback)["messages"][0]
                self.assertEqual(row["text"], "正文")

    def test_direct_upload(self):
        def direct(name="secret.opus", raw=b"voice", group="", date="2026-12-22"):
            result = importer.parse_file(name, raw, group, media_date=date, recognize=self.recognize)
            return result["messages"][0]

        row = direct()
        self.assertEqual(row["group"], "附件导入")
        self.assertEqual(row["sender"], "附件导入")
        self.assertEqual(row["at"], "2026-12-22T12:00:00")
        self.assertEqual(row["caption"], "")
        self.assertEqual(row["parts"], [{"kind": "audio", "text": "语音1", "index": 0}])
        self.assertNotIn("secret", repr(row))
        self.assertEqual(row["id"], direct("renamed.OPUS")["id"])
        self.assertNotEqual(row["id"], direct(raw=b"voice2")["id"])
        self.assertNotEqual(row["id"], direct(group="其他")["id"])
        self.assertNotEqual(row["id"], direct(date="2026-12-23")["id"])

    def test_direct_requires_date_and_recognizer(self):
        for date in ("", None, "2026-1-01", "2026-02-29", "2026-12-22Z"):
            with self.subTest(date=date), self.assertRaises(ValueError):
                importer.parse_file("x.opus", b"x", media_date=date, recognize=self.recognize)
        for callback in (None, lambda *_: None, lambda *_: ("audio", "  ")):
            with self.assertRaises(ValueError):
                importer.parse_file("x.opus", b"x", media_date="2026-12-22", recognize=callback)
        self.assertEqual(self.reads, [])

    def test_image_formats_in_direct_and_zip(self):
        for ext in ("png", "jpeg", "jpg", "heic", "heif", "tiff", "tif", "webp"):
            with self.subTest(ext=ext):
                name = "private." + ext.upper()
                data = b"simulated image"
                direct = importer.parse_file(name, data, media_date="2026-12-22",
                                             recognize=self.recognize)["messages"][0]
                zipped = self.row(export(name + " (file attached)", **{"images/" + name: data}))
                for row in (direct, zipped):
                    self.assertEqual(row["media"], "image")
                    self.assertEqual(row["caption"], "")
                    self.assertEqual(row["text"], "收据 39 美元")
                    self.assertEqual(row["parts"], [{"kind": "image", "index": 0, "text": row["text"]}])
                    self.assertNotIn(name, repr(row))
                self.assertEqual(self.reads[-2:], [(r["id"], "." + ext, data) for r in (direct, zipped)])

    def test_mixed_media_incremental_recognition(self):
        raw = export("<attached: a.jpg>\nb.opus (file attached)\n请核对",
                     **{"a.jpg": b"photo", "b.opus": b"voice"})

        def extract(enabled):
            def recognize(mid, suffix, read):
                kind, text = {"jpg": ("image", "收据"), "opus": ("audio", "已付款")}[suffix[1:]]
                if kind in enabled:
                    self.reads.append(read())
                    return kind, text
                return None
            return importer.parse_file("订单.zip", raw, recognize=recognize)["messages"][0]

        audio = extract({"audio"})
        photo = extract({"image"})
        self.assertEqual(self.reads, [b"voice", b"photo"])
        both = extract({"audio", "image"})
        self.assertEqual(audio["id"], photo["id"])
        self.assertEqual(audio["parts"][0]["index"], 1)
        self.assertEqual(photo["parts"][0]["index"], 0)
        self.assertTrue(recognition.augment(audio, photo))
        self.assertEqual(audio, both)
        self.assertEqual(audio["text"], "请核对\n收据\n已付款")
        self.assertEqual(audio["media"], "image")
        self.assertFalse(recognition.augment(audio, extract({"audio"})))
        self.assertEqual(audio, both)

    def test_disabled_unmatched_and_oversized_images_not_opened(self):
        raw = export("<attached: a.jpg>\n<attached: b.webp>\n<attached: c.png>\n请核对",
                     **{"1/a.jpg": b"x", "2/a.jpg": b"y", "b.webp": b"z" * 300_000})
        with patch.object(importer._Attachments, "read", side_effect=AssertionError):
            self.assertEqual(importer.parse_file("订单.zip", raw)["messages"][0]["text"], "请核对")
        with self.assertRaises(ValueError):
            importer.parse_file("a.jpg", b"x", media_date="2026-12-22")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            refs = importer._Attachments(archive)
            with patch.object(archive, "open", side_effect=AssertionError):
                for name in ("a.jpg", "b.webp", "c.png"):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        refs.read(name)
        self.assertEqual(self.row(raw)["text"], "请核对")
        self.assertEqual(len(self.errors), 3)
        self.assertEqual(self.reads, [])


if __name__ == "__main__":
    unittest.main()
