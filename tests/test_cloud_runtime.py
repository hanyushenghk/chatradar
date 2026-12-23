"""AC-31..33. Run the worker's Python package without desktop providers or data."""

import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
MODULES = "demo engine priority importer recognition webhook digest".split()
RUN = """
import sys
sys.path.insert(0, 'bundle.zip')
import runtime
sys.stdout.buffer.write(runtime.dispatch(sys.stdin.buffer.read().decode()).encode())
"""


class WebRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        with zipfile.ZipFile(Path(cls.folder.name) / "bundle.zip", "w") as bundle:
            for name in MODULES:
                bundle.write(ROOT / (name + ".py"), name + ".py")
            for file in (ROOT / "src").glob("*.py"):
                bundle.write(file, "src/" + file.name)
            bundle.write(ROOT / "cloud/runtime.py", "runtime.py")

    def setUp(self):
        self.snapshots = {}

    def request(self, path, payload=None, media=None, now="2026-12-23T09:00:00", error=False):
        raw = json.dumps(dict(path=path, payload=payload, snapshots=self.snapshots, now=now, media=media))
        reply = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", RUN], cwd=self.folder.name, input=raw.encode()))
        if error:
            self.assertTrue(reply["error"])
            self.assertEqual(reply["writes"], {})
        else:
            self.assertNotIn("error", reply)
            if "jobs" in reply:
                self.assertEqual(set(reply), {"jobs"})
            else:
                self.snapshots.update(reply["writes"])
        return reply

    def test_demo_preview_and_separation(self):
        self.assertTrue(self.request("/api/state")["data"]["brief"]["count"])
        event = dict(space="demo", action="receive")
        self.assertEqual(self.request("/api/demo-event", event)["data"]["added"], 3)
        self.assertEqual(self.request("/api/demo-event", event)["data"]["duplicates"], 3)
        self.assertEqual(self.request("/api/state?space=personal")["data"]["messages"], [])
        txt = base64.b64encode(b"03/04/2026, 10:20 - QA: quote please").decode()
        batch = dict(space="personal", files=[dict(name="chat.txt", data=txt)])
        reply = self.request("/api/preview", batch, now="2026-12-24T09:00:00")
        self.assertTrue(reply["data"]["results"][0]["ambiguous"])
        self.assertEqual(reply["writes"], {})
        self.assertEqual(self.request("/api/import", batch)["writes"], {})
        self.request("/api/import", dict(batch, space="demo"), error=True)
        self.request("/api/prefs", dict(space="personal", patch={"watch": True}), error=True)
        self.request("/api/prefs", dict(space="personal", patch={"receive": True}), error=True)
        self.request("/api/state?space=guest", error=True)

    def test_browser_recognition_replay_digest_and_clear(self):
        sample = (ROOT / "examples/跨境采购群示例.zip").read_bytes()
        batch = dict(space="personal", files=[dict(name="test.zip", data=base64.b64encode(sample).decode(),
                                                   audio=True, image=True, language="zh")])
        jobs = self.request("/api/import", batch)["jobs"]
        self.assertEqual(len(jobs), 5)
        self.assertEqual(sum(j["kind"] == "audio" and j["language"] == "zh" for j in jobs), 2)
        self.assertTrue(all(base64.b64decode(j["base64"], validate=True) for j in jobs))
        self.assertFalse(self.snapshots)
        media = {j["key"]: "请回复报价 USD 102" for j in jobs}
        failed = jobs[0]["key"]
        media[failed] = ""
        first = self.request("/api/import", batch, media)["data"]["results"][0]
        self.assertEqual(first["media"]["failed"], 1)
        before = self.snapshots["personal"]
        retry = self.request("/api/import", batch)["jobs"]
        self.assertEqual([j["key"] for j in retry], [failed])
        self.assertEqual(before, self.snapshots["personal"])
        self.request("/api/import", batch, {failed: "周五截止，请回复。"})
        again = self.request("/api/import", batch)["data"]["results"][0]
        self.assertEqual((again["duplicates"], again["media"]["reused"]), (7, 5))
        self.assertNotIn(jobs[0]["base64"], self.snapshots["personal"])
        self.request("/api/prefs", dict(space="personal", patch=dict(schedule=True, autoDigest=True)))
        state = self.request("/api/state?space=personal")["data"]
        self.assertFalse(state["aiEnabled"])
        self.assertEqual(len(state["messages"]), 7)
        self.assertTrue(all("parts" not in m for m in state["messages"]))
        self.assertEqual(state["reports"][0]["digest"]["mode"], "extract")
        self.assertEqual(state["reports"][0]["date"], "2026-12-22")
        self.assertEqual(self.request("/api/state?space=personal")["writes"], {})
        newer = self.request("/api/state?space=personal", now="2026-12-28T10:00:00")["data"]
        self.assertEqual(newer["reportDates"], ["2026-12-27", "2026-12-22"])
        self.request("/api/clear", dict(space="personal", confirm=True))
        self.assertEqual(self.request("/api/state?space=personal")["data"]["messages"], [])
        self.assertEqual(sorted(p.name for p in Path(self.folder.name).iterdir()), ["bundle.zip"])


if __name__ == "__main__":
    unittest.main()
