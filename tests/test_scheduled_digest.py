"""Frozen clock, isolated records, no actual model or external data."""
import base64
from datetime import datetime, timedelta
import json
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import digest
import server

PERSONAL = "personal"
ON = {"schedule": True, "autoDigest": True}


def upload(group, text):
    raw = ("[2026/12/22, 09:01:00] User: " + text).encode()
    return {"name": group + ".txt", "data": base64.b64encode(raw).decode()}


def output(state):
    return dict(mode="model", provider="stub", summary="报价待确认。", reason="",
                ids=[m["id"] for m in state["messages"]],
                groups=len({m["group"] for m in state["messages"]}), total=len(state["messages"]))


class ScheduledDigest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = datetime(2026, 12, 23, 8, 0)
        self.s = server.Store(temp.name, lambda: self.now)
        self.s.add(PERSONAL, [upload("组甲", "[工具] 希望收到报价。"), upload("组乙", "[工具] 等报价。")])
        self.gen = patch.object(digest, "generate", side_effect=output)
        self.model = self.gen.start()
        self.addCleanup(self.gen.stop)

    def report(self):
        return self.s.state(PERSONAL, self.now.date().isoformat())["reports"][0]

    def test_default_migration_dependency_and_no_backfill(self):
        data = self.s._load(PERSONAL)
        del data["prefs"]["autoDigest"]
        self.s._save(PERSONAL, data)
        self.assertFalse(self.s.state(PERSONAL)["prefs"]["autoDigest"])
        self.assertFalse(self.s.state("demo")["prefs"]["autoDigest"])
        for bad in (True, "true", 1):
            with self.assertRaises(server.Invalid):
                self.s.preferences(PERSONAL, {"autoDigest": bad})
        self.s.preferences(PERSONAL, {"schedule": True})
        self.s.preferences(PERSONAL, ON)
        self.s.tick()
        self.model.assert_not_called()
        self.assertNotIn("digestPending", self.report())
        self.assertNotIn("digest", self.report())
        self.s.preferences(PERSONAL, {"schedule": False})
        self.assertFalse(self.s.state(PERSONAL)["prefs"]["autoDigest"])

    def test_frozen_sources_restart_once_and_latest_date(self):
        self.s.preferences(PERSONAL, ON)
        self.assertTrue(self.report()["digestPending"])
        self.assertNotIn("_digestJob", self.report())
        self.model.assert_not_called()
        self.s.add(PERSONAL, [upload("新到", "[工具] 迟到的消息。")])
        self.s = server.Store(self.s.root, lambda: self.now)
        self.s.tick()
        self.s.tick()
        self.s = server.Store(self.s.root, lambda: self.now)
        self.s.tick()
        self.model.assert_called_once()
        state = self.model.call_args.args[0]
        self.assertEqual(state["date"], "2026-12-22")
        self.assertEqual(len(state["messages"]), 2)
        self.assertNotIn("迟到", json.dumps(state, ensure_ascii=False))
        r = self.report()
        self.assertNotIn("digestPending", r)
        self.assertEqual(r["digest"], output(state))
        self.assertEqual(len(self.s.state(PERSONAL)["messages"]), 3)
        self.now += timedelta(days=1)
        self.s.tick()
        self.assertEqual(self.report()["count"], 0)
        self.assertNotIn("digest", self.report())
        self.model.assert_called_once()

    def test_filtered_sources_never_sent(self):
        self.s.preferences(PERSONAL, {**ON, "exclude": ["工具"]})
        self.s.tick()
        self.model.assert_not_called()
        self.assertNotIn("digestPending", self.report())
        self.assertEqual(self.report()["count"], 2)

    def test_model_unavailable_extract_contract(self):
        self.gen.stop()
        offline = SimpleNamespace(status=lambda: dict(ready=False, reason="模拟离线", provider="stub"))
        with patch.object(digest, "_backend", return_value=offline):
            self.s.preferences(PERSONAL, ON)
            self.s.tick()
        result = self.report()["digest"]
        self.assertEqual(result["mode"], "extract")
        self.assertEqual(result["reason"], "模拟离线")
        self.assertEqual(result["groups"], 2)
        self.assertEqual(result["total"], 2)
        self.assertEqual(len(result["ids"]), 2)

    def test_failure_private_and_never_retried(self):
        self.model.side_effect = RuntimeError("sensitive detail")
        self.s.preferences(PERSONAL, ON)
        extracts = self.report()["extracts"]
        self.s.tick()
        self.s.tick()
        report = self.report()
        self.assertTrue(report["digestError"])
        self.assertNotIn("sensitive detail", str(report))
        self.assertEqual(report["extracts"], extracts)
        self.assertNotIn("digestPending", report)
        self.model.assert_called_once()

    def test_interrupted_restart_is_not_replayed(self):
        self.s.preferences(PERSONAL, ON)
        data = self.s._load(PERSONAL)
        data["reports"][0]["_digestJob"]["started"] = True
        self.s._save(PERSONAL, data)
        self.s = server.Store(self.s.root, lambda: self.now)
        self.s.tick()
        self.assertIn("中断", self.report()["digestError"])
        self.assertNotIn("digestPending", self.report())
        self.model.assert_not_called()

    def run_race(self, change):
        entered, release = threading.Event(), threading.Event()

        def pause(state):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("blocked")
            return output(state)

        self.model.side_effect = pause
        self.s.preferences(PERSONAL, ON)
        self.s.tick(background=True)
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(self.s.lock.acquire(timeout=0.5))
            self.s.lock.release()
            self.s.tick()
            self.assertTrue(self.report()["digestPending"])
            change()
        finally:
            release.set()
        self.assertTrue(self.s._digesting.acquire(timeout=1))
        self.s._digesting.release()
        self.model.assert_called_once()
        self.assertNotIn("digest", self.report())

    def test_cancelling_and_reenabling_never_commits_late(self):
        def pause_resume():
            self.s.preferences(PERSONAL, {"autoDigest": False})
            self.s.preferences(PERSONAL, ON)
        self.run_race(pause_resume)
        self.s.tick()
        self.assertNotIn("digestPending", self.report())
        self.model.assert_called_once()

    def test_clear_and_recreate_same_second(self):
        def clear():
            self.s.clear(PERSONAL, True)
            self.assertFalse(self.s.state(PERSONAL)["prefs"]["autoDigest"])
            self.s.add(PERSONAL, [upload("组丙", "说明新情况。")])
            self.s.preferences(PERSONAL, ON)
        self.run_race(clear)
        self.assertTrue(self.report()["digestPending"])
        self.s.tick()
        self.assertEqual(self.report()["digest"]["total"], 1)


if __name__ == "__main__":
    unittest.main()
