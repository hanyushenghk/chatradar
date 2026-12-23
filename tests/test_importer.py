import io
import stat
import unittest
import zipfile
from unittest.mock import patch

from importer import parse_file

LINE = "12/21/26, 3:01 PM - Kai: Ready?".encode()


def archive(*entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for key, data in entries:
            z.writestr(key, data)
    return buf.getvalue()


class TestImporter(unittest.TestCase):
    def test_android_and_ios_equivalence(self):
        lines = [
            LINE,
            "\ufeff\u200e[21/12/2026, 15:01:00] Kai: Ready?".encode(),
            "[2026年12月21日 下午3:01:00] Kai：Ready?".encode("utf-16"),
            "12.21.26, 3:01\u202fP.M. - Kai: Ready?".encode(),
            "[2026/12/21 15:01] Kai: Ready?".encode(),
        ]
        for line in lines:
            with self.subTest(line=line):
                result = parse_file("WhatsApp Chat with Notes.txt", line)
                self.assertEqual(result, parse_file("Notes.txt", LINE))
                msg = result["messages"][0]
                self.assertEqual(msg["at"], "2026-12-21T15:01:00")
                self.assertEqual(msg["group"], "Notes")

    def test_multiline_repeated_same_minute(self):
        content = "2026/12/21 09:10 - 林文: 预算: 200 美元\r\n\r\n新要求：每个群可筛选。\r\n"
        messages = parse_file("测试.TXT", (content * 2).encode())["messages"]
        self.assertEqual(len(messages), 2)
        self.assertNotEqual(messages[0]["id"], messages[1]["id"])
        self.assertEqual(messages[0]["text"], "预算: 200 美元\n\n新要求：每个群可筛选。")
        self.assertEqual(messages[0]["id"], parse_file("测试.txt", content.encode())["messages"][0]["id"])
        self.assertNotEqual(messages[0]["id"], parse_file("测试.txt", content.encode(), "另一个群")["messages"][0]["id"])

    def test_skip_invalid_system_and_media(self):
        raw = """[21/12/2026, 12:00:00 AM] Li: <img src="x" onerror="...">
[21/12/2026, 12:01:00 AM] Li: <Media omitted>
[21/12/2026, 12:02:00 AM] Li: ‎<attached: 00000001-IMAGE.jpg>
[21/12/2026, 12:03:00 AM] Li joined the group
[21/12/2026, 12:04:00 AM] Test: Messages and calls are end-to-end encrypted.
[31/02/2026, 09:00:00] Li: 日期无效
[21/12/2026, 12:00:00 PM] Kai: noon""".encode()
        res = parse_file("Test.txt", raw)
        self.assertEqual(res["skipped"], 5)
        self.assertIn("日期", res["warnings"][0])
        midnight, noon = res["messages"]
        self.assertTrue(midnight["at"].endswith("T00:00:00"))
        self.assertEqual(midnight["text"], '<img src="x" onerror="...">')
        self.assertTrue(noon["at"].endswith("T12:00:00"))

    def test_dates_ambiguous_mixed_and_explicit(self):
        raw = b"3/4/26, 08:10 - A: Hi"
        default = parse_file("T.txt", raw)
        self.assertTrue(default["warnings"])
        self.assertEqual(default["messages"][0]["at"][:10], "2026-03-04")
        self.assertEqual(parse_file("T.txt", raw, order="dmy")["messages"][0]["at"][:10], "2026-04-03")
        with_dmy = raw + b"\n13/4/26, 08:10 - A: test"
        self.assertEqual(parse_file("T.txt", with_dmy)["messages"][0]["at"][:10], "2026-04-03")
        with self.assertRaisesRegex(ValueError, "混有"):
            parse_file("T.txt", with_dmy + b"\n" + LINE)

    def test_archive_preference_for_export(self):
        exported = archive(("_chat.txt", LINE), ("notes.txt", b"ignore"), ("foo/bar.jpg", b"other"))
        res = parse_file("WhatsApp Chat - Work.zip", exported)
        self.assertEqual(res, parse_file("Work.txt", LINE))
        self.assertEqual(parse_file("A.zip", exported, "B")["messages"][0]["group"], "B")
        nested = archive(("Work/WhatsApp Chat with Team.txt", LINE), ("README.txt", b"other"))
        self.assertEqual(parse_file("Work.zip", nested)["messages"][0]["group"], "Team")

    def test_joined_emoji_group_and_invisible_group(self):
        self.assertEqual(parse_file("👩‍💻.txt", LINE)["messages"][0]["group"], "👩‍💻")
        with self.assertRaises(ValueError):
            parse_file("X.txt", LINE, "\u200d")

    def test_reject_unsafe_unsupported_and_damaged(self):
        link = zipfile.ZipInfo("link.txt")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for z in [b"bad", archive(("a.txt", LINE), ("b.txt", LINE)),
                  archive(("img.png", b"data")), archive((link, LINE)),
                  archive(("a.txt", LINE), ("../t", b"x")),
                  archive(("C:\\windows\\chat.txt", LINE)), archive(("/tmp/chat.txt", LINE)),
                  archive(("a.txt", b"a" * 1_000_000))]:
            with self.subTest(size=len(z)), self.assertRaises(ValueError):
                parse_file("test.zip", z)

    def test_invalid_input_and_limits(self):
        for args in [("Empty.txt", b""), ("T.txt", b"\x00Binary"), ("T.txt", b"\xff"),
                     ("No.txt", b"hello"), ("T.txt", LINE, "X" * 81),
                     ("T.csv", LINE), ("T.txt", LINE, "", "ymd"),
                     ("T.txt", LINE, "bad\nname")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                parse_file(*args)
        with patch("importer.MAX_BYTES", 8), self.assertRaises(ValueError):
            parse_file("T.txt", LINE)
        with patch("importer.MAX_MESSAGES", 1), self.assertRaises(ValueError):
            parse_file("T.txt", LINE + b"\n" + LINE)
