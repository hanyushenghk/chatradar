"""Service boundaries. No sockets, live accounts, model providers or user snapshots."""

from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from src import inbox, reports, views
from src.contracts import Invalid
from src.domain import fresh
from src.imports import commit_import
from src.storage import SnapshotRepository


NOW = datetime(2026, 12, 23, 10)


class ServiceLayersTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = SnapshotRepository(Path(tmp.name) / "data")

    def test_repository_validates_names_for_reads_and_writes(self):
        for name in ("../outside", "admin", "", None):
            with self.subTest(space=name), self.assertRaises(Invalid):
                self.repo.load(name, None)
            with self.subTest(space=name), self.assertRaises(Invalid):
                self.repo.save(name, {})
        self.assertFalse((self.repo.root.parent / "outside.json").exists())
        self.assertEqual(list(self.repo.root.glob("*.json")), [])

    def test_repository_does_not_follow_or_replace_snapshot_links(self):
        target = self.repo.root.parent / "other.json"
        target.write_text("{}")
        link = self.repo.root / "personal.json"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            self.repo.load("personal", None)
        with self.assertRaises(OSError):
            self.repo.save("personal", fresh("personal"))
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(), "{}")

    def test_rechecking_authorization_does_not_destroy_consent(self):
        state = fresh("personal")
        state.update(receiveScope="approved")
        state["prefs"]["receive"] = True
        self.repo.save("personal", state)
        for hook in (None, SimpleNamespace(scope="different")):
            self.assertFalse(self.repo.load("personal", hook)["prefs"]["receive"])
        self.assertTrue(self.repo.load("personal", SimpleNamespace(scope="approved"))["prefs"]["receive"])
        self.repo.save("demo", state)
        self.assertFalse(self.repo.load("demo", SimpleNamespace(scope="approved"))["prefs"]["receive"])

    def test_inbox_observation_and_commit_are_separate(self):
        state = fresh("personal")
        (self.repo.files / "notes.txt").write_bytes(b"12/22/2026, 09:40 - Test: Hello")
        observed, items, rows, changed = inbox.scan(self.repo.files, {}, state)
        self.assertEqual((items, rows, changed), ([], [], False))
        observed, items, rows, changed = inbox.scan(self.repo.files, observed, state)
        self.assertEqual([item["name"] for item in items], ["notes.txt"])
        self.assertFalse(rows)
        self.assertEqual(state["seen"], observed)
        self.assertFalse(self.repo.load("personal", None)["seen"])
        self.repo.save("personal", state)
        _, items, _, _ = inbox.scan(self.repo.files, observed, self.repo.load("personal", None))
        self.assertFalse(items)

    def test_replacement_revokes_only_the_affected_edition(self):
        state = fresh("personal")
        state["prefs"].update(schedule=True, autoDigest=True)
        state["messages"] = [dict(id="a", at="2026-12-22T10:30:00", group="Sample", sender="A", text="请回复")]
        self.assertTrue(reports.create_due("personal", state, NOW))
        edition, = state["reports"]
        token = edition["_digestJob"]["token"]
        state["reports"].append(dict(date="2026-12-21", digestPending=True,
                                     _digestJob=dict(token="unchanged", topics=[["b"]])))
        updated = dict(state["messages"][0], caption="请回复",
                       parts=[dict(index=0, kind="image", key="private-key", text="收据 USD 42")])
        commit_import(state, [(dict(media={}), [updated])], NOW)
        self.assertEqual(edition["staleIds"], ["a"])
        self.assertFalse(reports.finish_digest(state, token, {"summary": "stale"}, ""))
        self.assertTrue(reports.finish_digest(state, "unchanged", {"summary": "saved"}, ""))
        self.assertNotIn("digest", edition)
        self.assertEqual(state["reports"][1]["digest"], {"summary": "saved"})
        self.repo.save("personal", state)
        public = views.workspace("personal", self.repo.load("personal", None), NOW.date(), None, False)
        self.assertNotIn("private-key", json.dumps(public))
        self.assertEqual(public["messages"][0]["mediaKinds"], ["image"])
        self.assertEqual(self.repo.load("personal", None), state)


if __name__ == "__main__":
    unittest.main()
