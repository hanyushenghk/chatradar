"""AC-24 checks. Set CHATRADAR_TEST_VISION=1 to also exercise macOS Vision."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_text as ocr


def blank(width, height):
    """A valid one-bit PNG, only for checking pixel bounds and no-text behavior."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    data = zlib.compress(bytes((1 + (width+7)//8) * height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


class ImageTextTests(unittest.TestCase):
    @patch.object(ocr, "_worker")
    def test_invalid_input_never_builds(self, worker):
        for raw, suffix in ((b"abc", ".exe"), (b"abc", "../x.png"), ("text", ".jpg"),
                            (b"", ".png"), (bytes(ocr.MAX_BYTES + 1), ".jpg")):
            with self.assertRaises(ValueError):
                ocr.recognize(raw, suffix)
        worker.assert_not_called()

    @patch.object(ocr, "_worker", side_effect=ValueError("secret"))
    def test_unavailable_status(self, worker):
        status = ocr.status()
        self.assertFalse(status["ready"])
        self.assertNotIn("secret", str(status))
        self.assertEqual(set(status), {"ready", "provider", "reason"})

    @patch.object(ocr, "_worker", return_value="bin")
    @patch.object(ocr.subprocess, "run")
    def test_language_independence_and_aliases(self, run, worker):
        run.return_value = subprocess.CompletedProcess([], 0, b"a\nb\n")
        for suffix, fmt in ocr.FORMATS.items():
            self.assertEqual(ocr.recognize(b"secret", suffix.upper(), "es"), "a\nb")
            args, opts = run.call_args
            self.assertEqual(args[0], ["bin", fmt])
            self.assertEqual(opts["input"], b"secret")
            self.assertEqual(opts["timeout"], ocr.TIMEOUT)
            self.assertIs(opts["stderr"], subprocess.DEVNULL)

    @patch.object(ocr, "_worker", return_value="bin")
    @patch.object(ocr.subprocess, "run")
    def test_private_errors(self, run, worker):
        for rc, output in [(i, b"secret") for i in (2, 3, 4, 5, 6, -9)] + [
                (0, b""), (0, b"\xff"), (0, b"secret\x00"), (0, b"x"*12001)]:
            run.return_value = subprocess.CompletedProcess([], rc, output)
            with self.assertRaises(ValueError) as err:
                ocr.recognize(b"secret", ".png")
            self.assertNotIn("secret", str(err.exception))
        run.side_effect = subprocess.TimeoutExpired("secret", 20)
        with self.assertRaisesRegex(ValueError, "超时"):
            ocr.recognize(b"secret", ".png")
        self.assertFalse(ocr._busy.locked())


@unittest.skipUnless(os.getenv("CHATRADAR_TEST_VISION") == "1", "Vision tests require macOS system services")
class VisionTests(unittest.TestCase):
    def test_documents(self):
        self.assertTrue(ocr.status()["ready"])
        base = ocr.ROOT / ".test-artifacts" / "v3"
        for name, values in (("receipt.png", ("Total USD 128.50",)),
                             ("order.jpg", ("HK-2048", "付款截止", "2026/12/30")),
                             ("screen.png", ("请回复报价", "周五"))):
            p = base / name
            text = ocr.recognize(p.read_bytes(), p.suffix, "es")
            for value in values:
                self.assertIn(value, text)

    def test_image_limits(self):
        self.assertTrue(ocr.status()["ready"])
        for raw, suffix, reason in ((b"broken", ".png", "损坏"),
                                    (blank(640, 320), ".png", "未识别"),
                                    (blank(640, 320), ".jpg", "格式"),
                                    (blank(12001, 100), ".png", "像素"),
                                    (blank(5000, 5000), ".png", "像素")):
            with self.assertRaisesRegex(ValueError, reason):
                ocr.recognize(raw, suffix)


if __name__ == "__main__":
    unittest.main()
