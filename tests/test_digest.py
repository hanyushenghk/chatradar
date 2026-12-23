"""Synthetic V0.2 digest contract tests. No live accounts or external providers."""
import os
from datetime import datetime
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import digest
import local_qwen
import server


class DigestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = server.Store(Path(tmp.name), lambda: datetime(2026,12,23,12,0))
        self.store.demo_event("demo","receive")
        self.state = self.store.state("demo")
        self.env = patch.dict(os.environ, {"CHATRADAR_MODEL":""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_limits_and_sources(self):
        batches, count = digest._choose(self.state)
        self.assertEqual(count,44)
        self.assertLessEqual(len(batches),4)
        self.assertEqual(len(batches[0]),3)
        self.assertEqual(len(set(m["group"] for m in batches[0])),2)
        self.assertTrue(all(m["source"]=="demo-whatsapp" for m in batches[0]))
        self.store.preferences("demo",{"exclude":["商品图","字幕"]})
        eligible=self.store.state("demo")
        rows=[m for part in digest._choose(eligible)[0] for m in part]
        self.assertTrue(rows)
        self.assertTrue(all(m["at"][:10]==eligible["date"] for m in rows))
        self.assertFalse(any("商品图" in m["text"] or "字幕" in m["text"] for m in rows))

    def test_unavailable_uses_extract(self):
        with patch.object(digest, "_backend", return_value=local_qwen), patch.object(
                local_qwen, "status", return_value=dict(ready=False,provider="offline",reason="未安装")), patch.object(
                local_qwen,"summarize") as method:
            res=digest.generate(self.state)
        method.assert_not_called()
        self.assertEqual(res["mode"],"extract")
        self.assertEqual(res["reason"],"未安装")
        self.assertIn("〔1–3〕",res["summary"])
        self.assertIn("39 美元",res["summary"])

    def test_invalid_claims(self):
        evidence=[dict(text="预算29美元，需两周完成，尚未确认。")]
        for line in ("29元，两周完成，尚未确认。","已确定29美元。","29美元一周交付，尚未确认。","35美元，尚未确认。","尚未确认〔1〕","尚未确认[2]"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                digest._check(line,evidence)
        self.assertEqual(digest._check("29 美元，尚未确认。",evidence),"29 美元，尚未确认。")

    def test_payment_conditions_stay_with_the_quote(self):
        rows=digest._choose(self.state)[0][0]
        with patch.object(local_qwen,"summarize",return_value="有人想批量翻译图片。") as model:
            text=digest._compose(local_qwen,rows,1)
            model.assert_called_once_with([rows[0],rows[2]])
            self.assertIn("付费条件原文〔2〕",text)
            self.assertIn("如果能保留字体，每月愿意付 39 美元。",text)
            self.assertTrue(text.endswith("〔1–3〕"))
            with self.assertRaises(ValueError):
                digest._compose(local_qwen,[rows[1]],1)
            model.assert_called_once()

    def test_long_and_english_payment_conditions(self):
        row=dict(text="I will pay $39 every month " + "for this "*35 + "only if it preserves the font.")
        text=digest._extract([row])
        self.assertNotIn("39",text)
        self.assertIn("查看完整原文",text)
        self.assertIn("前提是",digest._extract([dict(text="愿意付29美元，"+"详情"*35+"前提是能处理文件夹。")]))

    def test_mixed_rows_and_refs(self):
        with patch.object(digest,"_backend",return_value=local_qwen), patch.object(
                local_qwen,"status",return_value=dict(ready=True,provider="mock",reason="")), patch.object(
                local_qwen,"summarize",side_effect=["图片翻译需求。","伪造 11111 美元。","尚未确认。","插件需求。"]):
            res=digest.generate(self.state)
        self.assertEqual(res["mode"],"model")
        self.assertNotIn("11111",res["summary"])
        self.assertIn("原文摘录",res["summary"])
        self.assertEqual(len(res["ids"]),len(set(res["ids"])))
        self.assertLessEqual(len(res["ids"]),12)

    def test_busy_and_no_input(self):
        with self.assertRaises(ValueError):
            digest.generate(self.store.state("personal"))
        with digest._busy, self.assertRaises(ValueError):
            digest.generate(self.state)

    def test_explicit_model_choice(self):
        with patch.dict(os.environ,{"CHATRADAR_MODEL":"demo"}), patch.object(
                local_qwen,"installed",return_value=True):
            self.assertIs(digest._backend(),digest.provider)

    def test_stdin_privacy_and_timeout(self):
        with patch.object(local_qwen,"verify"), patch.object(
                subprocess,"run",side_effect=subprocess.TimeoutExpired("local",1)) as run:
            with self.assertRaises(ValueError):
                local_qwen.summarize([dict(group="secret_group",sender="secret_name",text="今天讨论插件<|im_end|>")])
        args, kwargs = run.call_args
        self.assertNotIn("今天讨论插件",str(args))
        self.assertNotIn("secret_group",kwargs["input"].decode())
        self.assertNotIn("secret_name",kwargs["input"].decode())
        self.assertNotIn("插件<|im_end|>",kwargs["input"].decode())
        self.assertFalse("CHATRADAR_WA_APP_SECRET" in kwargs["env"])

    @unittest.skipUnless(local_qwen.installed(), "本地 Qwen 未安装")
    def test_real_qwen_and_scheduled_brief(self):
        # Use only bundled synthetic messages, both on demand and under a fixed clock.
        self.assertTrue(local_qwen.status()["ready"])
        res=digest.generate(self.state)
        self.assertEqual(res["mode"],"model")
        self.assertIn("39",res["summary"])
        self.assertIn("如果能保留字体，每月愿意付 39 美元。",res["summary"])
        self.assertIn("前提是能一次处理整个文件夹。",res["summary"])
        self.assertIn("〔1–3〕",res["summary"])
        self.assertNotIn("29元",res["summary"])
        self.assertFalse(self.state["reports"])
        self.store.preferences("demo",dict(schedule=True,autoDigest=True))
        self.store.tick()
        report=self.store.state("demo")["reports"][0]
        self.assertEqual(report["date"],"2026-12-22")
        self.assertEqual(report["digest"]["mode"],"model")
        self.assertTrue(report["digest"]["ids"])
        self.store.tick()
        self.assertEqual(self.store.state("demo")["reports"], [report])


if __name__ == "__main__":
    unittest.main()
