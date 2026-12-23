"""Offline and simulated checks for AC-23. Run from chatradar/."""
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import speech

FIX = speech.ROOT / ".test-artifacts" / "v3"


def blank(seconds):
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(bytes(32000 * seconds))
    return data.getvalue()


class SpeechTests(unittest.TestCase):
    def test_input_validation(self):
        with patch.object(speech, "status") as probe:
            for args in ((b"", ".wav"), (b"a", "../a.wav"), (b"a", ".wav", ["en"]),
                         (b"a", ".wav", "unknown"), (bytes(speech.MAX_BYTES+1), ".wav")):
                with self.assertRaises(ValueError):
                    speech.transcribe(*args)
            probe.assert_not_called()

    def test_unavailable(self):
        with patch.object(speech, "_verify", side_effect=OSError("/secret")):
            self.assertFalse(speech.status()["ready"])
            with self.assertRaisesRegex(ValueError, "校验失败") as error:
                speech.transcribe(b"a", ".wav")
            self.assertNotIn("secret", str(error.exception))

    @patch.object(speech, "_verify")
    @patch.object(speech.subprocess, "run")
    def test_language_and_cleanup(self, run, _):
        for lang in "auto zh en es pt fr de ja ko ar hi ru it".split():
            run.return_value = subprocess.CompletedProcess([], 0, b" ok ")
            self.assertEqual(speech.transcribe(b"secret", ".MP3", lang), "ok")
            args, kwargs = run.call_args
            self.assertEqual(args[0][-3:-1], ["input.mp3", lang])
            self.assertNotIn("secret", str(args))
            self.assertFalse(Path(kwargs["cwd"]).exists())

    @patch.object(speech, "_verify")
    @patch.object(speech.subprocess, "run")
    def test_private_failures(self, run, _):
        for rc, body in ((2, b"secret"), (3, b"secret"), (4, b"secret"), (5, b"secret"),
                         (-9, b"secret"), (0, b"\xff"), (0, b""), (0, b"secret\x00"),
                         (0, b"x"*12001)):
            run.return_value = subprocess.CompletedProcess([], rc, body)
            with self.assertRaises(ValueError) as error:
                speech.transcribe(b"secret", ".ogg")
            self.assertNotIn("secret", str(error.exception))
        run.side_effect = subprocess.TimeoutExpired("secret", 55)
        with self.assertRaisesRegex(ValueError, "超时"):
            speech.transcribe(b"secret", ".aac")
        self.assertFalse(speech._busy.locked())

    @unittest.skipUnless(speech.MODEL.is_file(), "no local model")
    def test_reject_real_silence_damage_duration(self):
        self.assertTrue(speech.status()["ready"])
        for data, reason in ((blank(1), "清晰语音"), (blank(181), "180"), (b"not-audio", "损坏")):
            with self.assertRaisesRegex(ValueError, reason):
                speech.transcribe(data, ".wav")

    @unittest.skipUnless(speech.MODEL.is_file() and (FIX / "en.wav").is_file(), "no local ASR fixtures")
    def test_real_quotes(self):
        for key, amount in (("en", "$200"), ("zh", "2000")):
            self.assertIn(amount, speech.transcribe((FIX / (key+".wav")).read_bytes(), ".wav"))


if __name__ == "__main__":
    unittest.main()
