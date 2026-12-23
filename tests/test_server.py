"""Run from chatradar via python3 -m unittest discover -s tests -p test_server.py."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import server


TEXT = b"[2026/12/20, 08:20:12] Ava: [News] show prior message\n12/21/26, 10:40 AM - Mia: later text"
PERSONAL = "personal"


def upload(name="Team.txt", raw=TEXT):
    return {"name": name, "data": base64.b64encode(raw).decode()}


class LocalStoreTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.dir = Path(root.name)
        self.now = datetime(2026, 12, 21, 8, 0)
        self.store = server.Store(self.dir, lambda: self.now)

    def test_first_upload_all_errors(self):
        result = self.store.add(PERSONAL,[upload("wrong.zip")])
        self.assertEqual(result["date"],"2026-12-21")
        self.assertTrue(result["results"][0]["error"])
        self.assertEqual(self.store.state(PERSONAL)["messages"],[])

    def test_partial_files_and_idempotence(self):
        items = [upload(), upload("Bad.zip"), upload("Other.txt"), {"name": "bad.txt", "data": "*"}]
        result = self.store.add(PERSONAL, items)
        self.assertEqual(result["date"], "2026-12-21")
        self.assertEqual([r["added"] for r in result["results"]], [2, 0, 2, 0])
        self.assertEqual([bool(r["error"]) for r in result["results"]], [False, True, False, True])
        self.assertEqual(self.store.add(PERSONAL, items[:1])["results"][0]["duplicates"], 2)
        state = self.store.state(PERSONAL)
        self.assertEqual(state["dates"], ["2026-12-21", "2026-12-20"])
        self.assertEqual(len(state["messages"]), 4)
        self.assertEqual(state["brief"]["count"], 2)
        old = self.store.state(PERSONAL, "2026-12-20")
        self.assertEqual(len(old["messages"]), 2)
        self.assertNotIn("later text", json.dumps(old))
        self.assertNotIn("later text", json.dumps(self.store.state("demo")))
        self.assertEqual((self.dir / "personal.json").stat().st_mode & 0o777, 0o600)

    def test_concurrent_dedupe_and_atomic_rollback(self):
        with ThreadPoolExecutor(max_workers=4) as workers:
            results = list(workers.map(lambda _: self.store.add(PERSONAL, [upload()]), range(6)))
        self.assertEqual(sum(r["results"][0]["added"] for r in results), 2)
        with patch.object(server.os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                self.store.add(PERSONAL, [upload("Second.txt")])
        self.assertEqual(len(self.store.state(PERSONAL)["messages"]), 2)
        self.assertFalse(list(self.dir.glob(".writing-*")))

    def test_prefs_and_reopen(self):
        patch_data = {"keywords": ["SEO", " SEO "], "following": ["t_1"], "done": ["m_1"]}
        self.store.preferences(PERSONAL, patch_data)
        prefs = server.Store(self.dir).state(PERSONAL)["prefs"]
        self.assertEqual(prefs["keywords"], ["SEO"])
        for key in ("following", "done"):
            self.assertEqual(prefs[key], patch_data[key])
        self.assertEqual(self.store.state("demo")["prefs"]["following"], [])
        for change in ({"time": "24:00"}, {"done": 1}, {"schedule": 1}, {"key": 2}, {"keywords": [""]}):
            with self.assertRaises(server.Invalid):
                self.store.preferences(PERSONAL, change)
        with self.assertRaises(server.Invalid):
            self.store.preferences("demo", {"watch": True})
        with self.assertRaises(server.Invalid):
            self.store.clear(PERSONAL, 1)

    def test_schedule_restart_and_history(self):
        self.store.add(PERSONAL, [upload()])
        self.now -= timedelta(seconds=1)
        self.store.preferences(PERSONAL, {"time": "08:00", "schedule": True})
        self.assertEqual(self.store.state(PERSONAL)["reports"][0]["date"], "2026-12-19")
        self.now += timedelta(seconds=1)
        self.store.tick()
        self.store.tick()
        rows = self.store.state(PERSONAL)["reports"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["date"], "2026-12-20")
        self.assertEqual(rows[0]["count"], 1)
        self.assertTrue(rows[0]["topics"])
        self.assertIn("show prior message", rows[0]["extracts"][0])
        self.now += timedelta(days=1, minutes=1)
        restarted = server.Store(self.dir, lambda: self.now)
        restarted.tick()
        restarted.tick()
        self.assertEqual(len(restarted.state(PERSONAL)["reports"]), 3)
        history = restarted.state(PERSONAL, "2026-12-20")
        self.assertEqual(history["reportDates"][0], "2026-12-21")
        self.assertNotIn("later text", json.dumps(history))

    def test_bad_snapshot_is_preserved_and_other_space_runs(self):
        damaged = self.dir / "personal.json"
        damaged.write_text("{", encoding="utf-8")
        with patch("server.sys.stderr"):
            self.store.tick()
        self.assertEqual(damaged.read_text(encoding="utf-8"), "{")
        self.assertEqual(self.store.state("demo")["reports"][0]["date"], "2026-12-20")

    def test_inbox_permissions_and_clear(self):
        folder = self.dir / "inbox"
        source = folder / "Team.txt"
        source.write_bytes(TEXT[:20])
        (folder / "broken.zip").write_bytes(b"bad")
        (self.dir / "private.txt").write_bytes(TEXT)
        (folder / "link.txt").symlink_to(self.dir / "private.txt")
        self.store.tick()
        self.store.tick()
        self.assertEqual(self.store.state(PERSONAL)["inbox"], [])
        self.store.preferences(PERSONAL, {"watch": True})
        self.store.tick()
        source.write_bytes(TEXT)
        self.store.tick()
        self.assertEqual(self.store.state(PERSONAL)["messages"], [])
        self.store.tick()
        self.store.tick()
        state = self.store.state(PERSONAL)
        self.assertEqual(len(state["messages"]), 2)
        self.assertEqual(len(state["inbox"]), 2)
        self.assertEqual({r["name"] for r in state["inbox"]}, {"Team.txt", "broken.zip"})
        self.assertTrue(any(r["error"] for r in state["inbox"]))
        self.store.clear(PERSONAL, True)
        self.store.tick()
        self.store.tick()
        state = self.store.state(PERSONAL)
        self.assertFalse(state["prefs"]["watch"])
        self.assertEqual(state["messages"], [])
        self.assertEqual(state["inbox"], [])
        self.assertEqual(source.read_bytes(), TEXT)

    def test_inbox_replaced(self):
        self.store.add(PERSONAL, [upload()])
        self.store.preferences(PERSONAL, {"watch": True, "schedule": True})
        self.now += timedelta(days=1)
        self.store.files.rename(self.dir / "saved")
        self.store.files.symlink_to(self.dir / "saved", target_is_directory=True)
        self.store.tick()
        state = self.store.state(PERSONAL)
        self.assertFalse(state["prefs"]["watch"])
        self.assertTrue(state["inbox"][0]["error"])
        self.assertEqual(state["reports"][0]["date"], "2026-12-21")

    def test_ai_ids(self):
        self.store.add(PERSONAL, [upload()])
        m = self.store.state(PERSONAL)["messages"][0]
        with patch.object(server.ai, "enabled", return_value=True), patch.object(
                server.ai, "summarize", return_value="local") as model:
            with self.assertRaises(server.Invalid):
                self.store.summarize("demo", [m["id"]])
            model.assert_not_called()
            self.assertEqual(self.store.summarize(PERSONAL, [m["id"]]), {"summary": "local"})
            model.assert_called_once_with([m])


class HttpTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.http = server.create_server(server.Store(temp.name), 0)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.http.shutdown)

    def request(self, path, payload=None, extra=None):
        connection = HTTPConnection(*self.http.server_address, timeout=5)
        try:
            headers = {"X-ChatRadar": "1", "Content-Type": "application/json"}
            headers.update(extra or {})
            body = json.dumps(payload) if payload is not None else None
            connection.request("POST" if body else "GET", path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
            return response.status, data
        finally:
            connection.close()

    def test_local_sample(self):
        status, package = self.request("/sample.zip")
        self.assertEqual(status, 200)
        self.assertEqual(package, (server.ROOT/"examples"/"跨境采购群示例.zip").read_bytes())
        self.assertEqual(self.request("/examples/sample.zip")[0],404)
        self.assertEqual(self.request("/sample.zip",extra={"Origin":"https://other.example"})[0],403)
        self.assertEqual(json.loads(self.request("/api/state?space=personal")[1])["messages"], [])

    def test_date_preview_is_read_only_and_import_requires_confirmation(self):
        sample = upload("orders.txt",b"26/07/15, 08:30 - Hidden: confidential material")
        query = "/api/state?space=personal"
        payload = dict(space=PERSONAL,files=[sample,upload("bad.zip"),upload("note.wav")])
        with patch.object(server.recognition,"run",side_effect=AssertionError):
            code, body = self.request("/api/preview",payload)
        self.assertEqual(code,200)
        self.assertNotIn(b"Hidden",body)
        self.assertNotIn(b"confidential",body)
        dates, invalid, media = json.loads(body)["results"]
        self.assertTrue(dates["ambiguous"])
        self.assertTrue({"dmy","ymd"} <= {v["value"] for v in dates["options"]})
        self.assertIn("2026-07-15", str(dates))
        self.assertIn("2015-07-26", str(dates))
        self.assertTrue(invalid["error"])
        self.assertFalse(media["ambiguous"])
        self.assertEqual(self.request("/api/preview",dict(payload,space="demo"))[0],400)
        self.assertEqual(self.request("/api/preview",payload,{"X-ChatRadar":"0"})[0],403)
        self.assertFalse(json.loads(self.request(query)[1])["messages"])
        results = json.loads(self.request("/api/import",payload)[1])["results"]
        self.assertTrue(results[0]["error"])
        self.assertFalse(json.loads(self.request(query)[1])["messages"])
        sample["order"]="ymd"
        self.assertEqual(json.loads(self.request("/api/import",payload)[1])["date"],"2026-07-15")
        self.assertEqual(json.loads(self.request(query)[1])["dates"], ["2026-07-15"])

    def test_inbox_never_guesses_ambiguous_dates(self):
        store = self.http.store
        store.preferences(PERSONAL,dict(watch=True))
        (store.files/"orders.txt").write_bytes(b"03/04/26, 08:30 - A: Check")
        store.tick()
        store.tick()
        state=store.state(PERSONAL)
        self.assertFalse(state["messages"])
        self.assertIn("日期",state["inbox"][0]["error"])

    def test_routes(self):
        self.assertEqual(self.request("/")[0], 200)
        for path in ("/.local/personal.json", "/../server.py", "/%2e%2e/server.py", "/nonexistent"):
            self.assertEqual(self.request(path)[0], 404)
        query = "/api/state?space=personal"
        for headers in ({"Origin": "null"}, {"Host": "invalid.example"}, {"X-ChatRadar": "0"},
                        {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.request(query, extra=headers)[0], 403)
        self.assertEqual(self.request(query + "&date=2026-02-31")[0], 400)
        self.assertEqual(self.request("/api/state?space=../unknown")[0], 400)
        payload = {"space": PERSONAL, "files": [upload()]}
        self.assertEqual(self.request("/api/import", payload, {"Origin": "https://invalid.example"})[0], 403)
        self.assertEqual(self.request("/api/import", payload, {"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(json.loads(self.request(query)[1])["messages"], [])
        origin = "http://127.0.0.1:" + str(self.http.server_port)
        self.assertEqual(self.request("/api/import", payload, {"Origin": origin})[0], 200)
        self.assertEqual(json.loads(self.request(query)[1])["brief"]["count"], 1)
        self.assertEqual(self.request("/api/prefs", {"space": PERSONAL, "patch": {"time": "10:20"}})[0], 200)
        self.assertEqual(self.request("/api/clear", {"space": PERSONAL, "confirm": True})[0], 200)
        self.assertEqual(json.loads(self.request(query)[1])["messages"], [])


if __name__ == "__main__":
    unittest.main()
