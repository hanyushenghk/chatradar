"""AC-26..30. V0.3 generated this fixture solely from the bundled synthetic ZIP."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import server
from api import assets
from src import http
from src.store import Store


class LegacySnapshot(unittest.TestCase):
    def test_reopen_replay_and_reopen_again(self):
        fixture = (Path(__file__).parent/"fixtures"/"v03.json").read_bytes()
        stored = json.loads(fixture)
        now = datetime(2026, 12, 23, 9)
        with tempfile.TemporaryDirectory() as tmp, patch("webhook.configured", return_value=None):
            path = Path(tmp)/"personal.json"
            path.write_bytes(fixture)
            store = Store(tmp, lambda: now)
            state = http.ROUTES["GET"]["/api/state"](store, {"space": ["personal"]})
            self.assertEqual(path.read_bytes(), fixture)
            self.assertEqual(state["date"],"2026-12-22")
            self.assertEqual(state["prefs"],stored["prefs"])
            self.assertEqual(state["reports"],stored["reports"])
            messages = state["messages"]
            self.assertEqual(len(messages),7)
            self.assertEqual([m["id"] for m in messages],[m["id"] for m in stored["messages"]])
            self.assertTrue(all("parts" not in m and "caption" not in m for m in messages))
            self.assertTrue(set(state["prefs"]["done"]) <= {t["id"] for t in state["brief"]["tasks"]})
            self.assertTrue(set(state["prefs"]["following"]) <= {t["id"] for t in state["brief"]["topics"]})
            item = dict(name="QA-Winter.zip", data=(server.ROOT/"examples"/"跨境采购群示例.zip").read_bytes(),
                        audio=True, image=True)
            with patch("recognition.run") as models:
                result, = store.add("personal", [item])["results"]
                models.assert_not_called()
            self.assertEqual((result["duplicates"],result["added"],result["media"]["reused"]),(7,0,5))
            reopened = server.Store(tmp, lambda: now)
            reopened.tick()
            self.assertEqual(reopened.state("personal"),state)
            self.assertEqual(reopened._load("personal"),stored)
            self.assertNotIn("QA-Winter",str(reopened.state("demo")))


class Boundaries(unittest.TestCase):
    def test_public_assets(self):
        self.assertEqual(assets.lookup("/")[0],server.ROOT / "web" / "index.html")
        for path in ("/src/http.py","/api/gateway.py","/server.py","/tests/fixtures/v03.json",
                     "/.local/personal.json","/web/../app.js","/scripts/setup_speech.py","/package.json"):
            self.assertIsNone(assets.lookup(path))
        with tempfile.TemporaryDirectory() as folder, patch.object(assets, "ROOT", Path(folder)):
            web=Path(folder)/"web"
            web.mkdir()
            (web/"app.js").symlink_to(server.ROOT/"server.py")
            (web/"secret.json").write_text("{}")
            self.assertIsNone(assets.lookup("/app.js"))
            self.assertNotIn("app.js",assets.web_assets())
            self.assertNotIn("secret.json",assets.web_assets())

    def test_method_contract(self):
        expected = {"GET": {"state","recognizers","model-status"},
                    "POST": {"preview","import","prefs","clear","ai","demo-event","digest"}}
        self.assertEqual(set(http.ROUTES),set(expected))
        for verb, names in expected.items():
            self.assertEqual(set(http.ROUTES[verb]),{"/api/"+name for name in names})
        self.assertIs(server.Store,Store)
