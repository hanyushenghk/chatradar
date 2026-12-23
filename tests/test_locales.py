"""Locale and calendar regressions for WhatsApp exports, with no network or files required."""
import io
import itertools
import unittest
import zipfile
from datetime import datetime
from unittest.mock import patch

import importer


def chat(*dates):
    return "\n".join(f"[{day}, 09:08:07] Private: hidden" for day in dates).encode()


def archive(text, name="media.jpg"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("_chat.txt", text)
        z.writestr(name, b"unrelated")
    return buf.getvalue()


class LocaleTests(unittest.TestCase):
    def test_192_templates(self):
        # Cover the public fixture's 4 orders x 3 separators x 2 wrappers x
        # 2 clocks x 2 precisions, varying the two year lengths independently.
        dates = [datetime(2026, 7, 15, 21, 45), datetime(2026, 11, 3, 10, 3)]
        expected = [d.isoformat() for d in dates]
        for order, sep, wrapper, hour, seconds, year in itertools.product(
                ("mdy", "dmy", "ymd", "ydm"), "/.-", ("[{} {}] QA: ok", "{}, {} - QA: ok"),
                ("%H:%M", "%I:%M"), ("", ":%S"), ("%Y", "%y")):
            date = sep.join(year if c == "y" else "%" + c for c in order)
            clock = hour + seconds + (" %p" if hour.startswith("%I") else "")
            fmt = wrapper.format(date, clock)
            with self.subTest(fmt=fmt):
                raw = "\n".join(d.strftime(fmt) for d in dates).encode()
                info = importer.inspect_dates("QA.txt", raw)
                self.assertIn(order, [x["value"] for x in info["options"]])
                if info["ambiguous"]:
                    with self.assertRaisesRegex(ValueError, "手动选择"):
                        importer.parse_file("QA.txt", raw, strict_dates=True)
                rows = importer.parse_file("QA.txt", raw, strict_dates=True,
                                           order=order if info["ambiguous"] else "auto")["messages"]
                self.assertEqual([r["at"] for r in rows], expected)
                manual = importer.parse_file("QA.txt", raw, order=order)["messages"]
                self.assertEqual(rows, manual)

    def test_ambiguous_short_year_needs_manual_choice(self):
        raw = chat("26/07/15")
        info = importer.inspect_dates("QA.txt", raw)
        self.assertTrue(info["ambiguous"])
        self.assertEqual({o["value"]: o["example"] for o in info["options"]},
                         {"ymd": "2026-07-15 09:08:07", "dmy": "2015-07-26 09:08:07"})
        self.assertTrue(importer.parse_file("QA.txt", raw)["warnings"])
        with self.assertRaisesRegex(ValueError, "日期顺序"):
            importer.parse_file("QA.txt", raw, strict_dates=True)
        for option in info["options"]:
            result = importer.parse_file("QA.txt", raw, order=option["value"], strict_dates=True)
            self.assertEqual(result["messages"][0]["at"], option["example"].replace(" ", "T"))

    def test_equivalence_and_informative_examples(self):
        for date in ("02/02/2026", "11/11/11", "26/07/26", "2026-03-04", "26年04月03日"):
            with self.subTest(date=date):
                self.assertFalse(importer.inspect_dates("QA.txt", chat(date))["ambiguous"])
        preview = importer.inspect_dates("QA.txt", chat("11/11/2026", "3/4/2026"))
        self.assertTrue(preview["ambiguous"])
        self.assertEqual({o["example"][:10] for o in preview["options"]}, {"2026-03-04", "2026-04-03"})
        self.assertEqual(preview["recommended"], "mdy")

    def test_mixed_valid_and_invalid_dates(self):
        raw = chat("2026/12/20", "12/21/26", "31/02/2026", "2026年12月22日")
        result = importer.parse_file("QA.txt", raw, strict_dates=True)
        self.assertEqual([m["at"][:10] for m in result["messages"]],
                         ["2026-12-20", "2026-12-21", "2026-12-22"])
        self.assertEqual(result["skipped"], 1)
        with self.assertRaisesRegex(ValueError, "混有"):
            importer.inspect_dates("QA.txt", chat("15/07/2026", "07/16/2026"))
        with self.assertRaisesRegex(ValueError, "日期"):
            importer.inspect_dates("QA.txt", chat("2026/02/31"))
        leap = importer.parse_file("QA.txt", chat("29/2/2024", "29/2/2025"), strict_dates=True)
        self.assertEqual(leap["skipped"], 1)
        self.assertEqual(leap["messages"][0]["at"][:10], "2024-02-29")

    def test_date_reversal_requires_repeated_evidence(self):
        raw = chat("31/01/26", "01/02/26")
        self.assertTrue(importer.inspect_dates("QA.txt", raw)["ambiguous"])
        raw = chat("31/01/26", "01/02/26", "28/02/26", "01/03/26")
        info = importer.inspect_dates("QA.txt", raw)
        self.assertFalse(info["ambiguous"])
        self.assertEqual(info["recommended"], "dmy")

    def test_preview_zip_reads_only_chat(self):
        text = chat("3/4/26")
        raw = archive(text)
        opened = []
        original = zipfile.ZipFile.open

        def monitor(z, member, *args, **kwargs):
            opened.append(member.filename)
            return original(z, member, *args, **kwargs)

        with patch.object(zipfile.ZipFile, "open", monitor):
            info = importer.inspect_dates("Secret.zip", raw)
        self.assertEqual(opened, ["_chat.txt"])
        self.assertEqual(info, importer.inspect_dates("QA.txt", text))
        for secret in ("Secret", "Private", "hidden", "media.jpg"):
            self.assertNotIn(secret, repr(info))
        with self.assertRaises(ValueError):
            importer.inspect_dates("QA.zip", archive(text, "../unsafe"))
        with self.assertRaises(ValueError):
            importer.inspect_dates("QA.png", b"123")

    def test_local_clocks_and_unicode(self):
        for header in (
            "[٢٠٢٦/٧/١٥، ٩:٤٥ م]", "۱۵/۰۷/۲۰۲۶، ۲۱:۴۵ -", "[2026年7月15日晚上9：45]",
            "[15 / 07 / 2026, 9:45\u202fp.\u00a0m.]", "15/7/2026, às 21:45 -",
            "15/07/2026 à 21 h 45 –", "[15.07.2026 um 21:45 Uhr]", "[2026/7/15 오후 9:45]",
            "[2026-07-15T21:45:00]", "[2026/7/15 午後9:45]", "[\u200f١٥\u200f/٧\u200f/٢٠٢٦، م ٩:٤٥]",
        ):
            with self.subTest(header=header):
                raw = (header + " 王：原文 ٤٥").encode()
                msg = importer.parse_file("QA.txt", raw, strict_dates=True)["messages"][0]
                self.assertEqual(msg["at"], "2026-07-15T21:45:00")
                self.assertEqual(msg["text"], "原文 ٤٥")

    def test_local_marker_and_notice_variants(self):
        for notice, omitted, attachment in (
            ("Los mensajes y las llamadas están cifrados de extremo a extremo", "<Multimedia omitido>",
             "<adjunto: media.jpg>"),
            ("As mensagens e as chamadas são protegidas com a criptografia de ponta a ponta",
             "<Mídia oculta>", "media.jpg (arquivo anexado)"),
            ("Les messages et les appels sont chiffrés de bout en bout", "Médias omis",
             "<pièce jointe : media.jpg>"),
            ("Nachrichten und Anrufe sind Ende-zu-Ende-verschlüsselt", "<Medien ausgeschlossen>",
             "media.jpg (Datei angehängt)"),
            ("訊息和通話均經過端對端加密", "<已省略媒體檔案>", "<附件：media.jpg>"),
        ):
            with self.subTest(attachment=attachment):
                prefix = "[2026-07-15 10:11] "
                raw = (prefix + notice + ": https://example.test/\n" +
                       "\n".join(prefix + "QA: " + s for s in
                                 (notice + ".", omitted, attachment + "\nCaption"))).encode()

                def recognize(_mid, suffix, read):
                    self.assertEqual((suffix, read()), (".jpg", b"unrelated"))
                    return "image", "OCR"

                result = importer.parse_file("QA.zip", archive(raw), recognize=recognize, strict_dates=True)
                self.assertEqual(result["skipped"], 3)
                self.assertEqual([row["text"] for row in result["messages"]], ["Caption\nOCR"])


if __name__ == "__main__":
    unittest.main()
