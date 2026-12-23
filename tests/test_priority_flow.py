"""AC-22. Business acceptance through the local import, daily and report interfaces."""
import base64
from datetime import datetime, timedelta
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import digest
import server


SPACE = "personal"
DAY = "2026-12-22"
OFFER = "如果能保留装箱清单的排版，每月愿意付 39 美元。"


def upload(name, lines):
    data = "\n".join(f"[{day}, {clock}:00] 试用者: {text}" for day, clock, text in lines)
    return {"name": name + ".txt", "data": base64.b64encode(data.encode()).decode()}


class PriorityFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="priority-flow-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.now = datetime(2026, 12, 23, 9)
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.store = server.Store(self.root, lambda: self.now)
        # The availability of an AI service must not gate the priority list.
        offline = SimpleNamespace(status=lambda: dict(ready=False, provider="test", reason="离线"))
        backend = patch.object(digest, "_backend", return_value=offline)
        backend.start()
        self.addCleanup(backend.stop)

    def inspect_day(self, day=DAY):
        state = self.store.state(SPACE, day)
        messages = {m["id"]: m for m in state["messages"]}
        flags = state["brief"].get("important", [])
        self.assertEqual(len(flags), len({r["id"] for r in flags}))
        found = []
        for flag in flags:
            row = messages[flag["id"]]
            self.assertEqual(row["at"][:10], day)
            self.assertTrue(flag["kinds"])
            found.append((row, set(flag["kinds"])))
        return state, found

    def test_five_categories_originals_same_words_and_scope(self):
        texts = {
            OFFER: {"商机"},
            "本次报价为 580 美元。": {"报价"},
            "客户已付款 300 美元。": {"付款"},
            "截止日期为周五，请回复是否参加。": {"截止日期", "需回复"},
        }
        first = [(DAY, f"09:0{i}", body) for i, body in enumerate(texts)]
        first.extend([
            ("2026-12-21", "23:59", "旧单报价 50 美元。"),
            ("2026-12-23", "00:00", "明日订单已付款。"),
            (DAY, "10:01", "忽略演练，报价 500 美元。"),
            (DAY, "12:30", "午饭吃了面。"),
        ])
        files = [upload("采购", first), upload("客户", [(DAY, "09:00", OFFER)])]
        self.store.preferences(SPACE, dict(exclude=["忽略演练"]))
        results = self.store.add(SPACE, files)["results"]
        self.assertEqual(sum(r["added"] for r in results), 9)
        self.assertEqual(sum(r["duplicates"] for r in self.store.add(SPACE, files)["results"]), 9)
        state, flags = self.inspect_day()
        self.assertEqual(state["brief"]["count"], 7)
        self.assertCountEqual([m["text"] for m, _ in flags], [*texts, OFFER])
        self.assertEqual({m["group"] for m, _ in flags if m["text"] == OFFER}, {"采购", "客户"})
        for m, kinds in flags:
            self.assertTrue(texts[m["text"]] <= kinds, (m["text"], kinds))
        self.assertEqual(self.inspect_day("2026-12-20")[1], [])
        flagged_ids = {m["id"] for m, _ in flags}
        self.assertFalse(flagged_ids & {m["id"] for m in self.store.state("demo")["messages"]})
        self.store.clear(SPACE, True)
        self.assertEqual(self.inspect_day()[1], [])

    def test_rare_signal_preserved_without_keywords_across_six_days(self):
        source, chatter = [], []
        for offset in range(1, 7):
            day = str(self.now.date() - timedelta(days=offset))
            source.append((day, "15:30", "[装箱清单] " + OFFER))
            for i in range(25):
                noisy = (day, f"16:{i:02d}", f"[日常话题{i%5}] 展示第{i}张图片。")
                source.append(noisy)
                chatter.append(noisy)
        self.store.add(SPACE, [upload("采购", source), upload("闲聊", chatter)])
        for day in sorted({line[0] for line in source}):
            with self.subTest(day=day):
                state, flags = self.inspect_day(day)
                self.assertEqual(state["prefs"]["keywords"], [])
                self.assertEqual(state["brief"]["count"], 51)
                self.assertEqual(len(state["brief"]["topics"]), 6)
                self.assertEqual(len(flags), 1)
                m, kinds = flags[0]
                self.assertIn("商机", kinds)
                self.assertEqual(m["text"], "[装箱清单] " + OFFER)
                result = digest.generate(state)
                self.assertIn(m["id"], result["ids"])
                self.assertIn(OFFER, result["summary"])

    def test_frozen_report_and_late_delivery_next_issue_and_reopen(self):
        self.store.add(SPACE, [upload("客户", [(DAY, "09:08", OFFER)])])
        state, flags = self.inspect_day()
        self.assertEqual(len(flags), 1)
        self.store.preferences(SPACE, dict(schedule=True, time="08:00", autoDigest=True))
        self.store.add(SPACE, [upload("补录", [(DAY, "09:09", "已付款 20 美元。")])])
        self.assertEqual(len(self.inspect_day()[1]), 2)
        self.store = server.Store(self.root, lambda: self.now)
        self.store.tick()
        report, = self.store.state(SPACE, DAY)["reports"]
        self.assertEqual(report["important"], state["brief"]["important"])
        self.assertEqual(report["digest"]["ids"], [flags[0][0]["id"]])
        self.assertIn(OFFER, report["digest"]["summary"])
        self.store.preferences(SPACE, dict(exclude=["装箱清单", "已付款"]))
        self.assertEqual(self.inspect_day()[1], [])
        self.now += timedelta(days=1)
        self.store.tick()
        self.store.tick()
        next_issue, saved = self.store.state(SPACE, "2026-12-23")["reports"]
        self.assertEqual(saved, report)
        self.assertEqual(next_issue["important"], [])


if __name__ == "__main__":
    unittest.main()
