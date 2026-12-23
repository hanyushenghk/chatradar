"""No model, network or account is required for these contract tests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import provider


SAMPLE = [
    {"group": "GroupA", "sender": "UserA", "at": "2026-12-23T09:00:00",
     "text": "有人需要批量翻译商品图吗？", "id": "secret-A"},
    {"group": "GroupB", "sender": "UserB", "at": "2026-12-23T09:05:00",
     "text": "需要，周五要看案例。", "id": "secret-B"},
]
SUCCESS = "两个群讨论商品图的批量翻译，有人希望周五看到案例。"


def reply(code, **fields):
    return SimpleNamespace(returncode=0, stdout=json.dumps(dict(fields, code=code)).encode())


class ProviderTest(unittest.TestCase):
    def install(self, obj):
        value = obj.start()
        self.addCleanup(obj.stop)
        return value

    def setUp(self):
        self.install(patch.dict(os.environ, CHATRADAR_MODEL="", PRIVATE_VALUE="server-secret"))
        self.install(patch.object(provider.sys, "platform", "darwin"))
        self.install(patch.object(provider.os, "uname", return_value=SimpleNamespace(release="25.1")))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.install(patch.object(provider, "_ROOT", self.root))
        self.source = self.root / "native" / "LocalModel.swift"
        self.source.parent.mkdir(mode=0o700)
        self.source.touch(mode=0o600)
        self.proc = self.install(patch.object(provider.subprocess, "run"))
        self.net = self.install(patch.object(provider.ai, "_post"))

    def test_apple_status_then_device_only_input(self):
        self.proc.side_effect = [reply("ready"), reply("ok", summary=SUCCESS)]
        status = provider.status()
        self.assertTrue(status["ready"])
        self.assertIn("Apple", status["provider"])
        self.assertEqual(provider.summarize(SAMPLE), SUCCESS)
        probe, generate = self.proc.call_args_list
        self.assertEqual(probe.kwargs["input"], b"")
        self.assertEqual(probe.args[0][-1], "status")
        self.assertEqual(generate.args[0][-1], "summarize")
        self.assertEqual(generate.args[0][0], "/usr/bin/swift")
        self.assertNotIn("PRIVATE_VALUE", generate.kwargs["env"])
        self.assertNotIn("周五", str(generate.args))
        text = generate.kwargs["input"].decode()
        self.assertNotIn("secret-", text)
        for row in SAMPLE:
            self.assertNotIn(row["sender"], text)
            self.assertNotIn(row["group"], text)
        self.assertEqual(json.loads(text)[1], ["09:05", "群2", "成员2", SAMPLE[1]["text"]])
        self.net.assert_not_called()

    def test_limited_and_masked_inputs(self):
        with self.assertRaises(ValueError):
            provider.summarize(SAMPLE * 16)
        for rows in ([], [{}], [dict(SAMPLE[0], text="  ")], [dict(SAMPLE[0], text=3)]):
            with self.assertRaises(ValueError):
                provider.summarize(rows)
        self.proc.assert_not_called()
        self.proc.return_value = reply("ok", summary=SUCCESS)
        long = [dict(r, text="字" * 4000) for r in SAMPLE]
        self.assertIn("截取", provider.summarize(long))
        self.assertLessEqual(sum(len(r[-1]) for r in json.loads(self.proc.call_args.kwargs["input"])), 1202)

    def test_apple_unavailability_and_transient_failures(self):
        for code, reason in [("disabled", "未开启"), ("not_ready", "尚未就绪"),
                             ("language", "中文"), ("busy", "正忙"), ("ineligible", "不支持")]:
            self.proc.return_value = reply(code, reason="sensitive detail")
            state = provider.status()
            self.assertFalse(state["ready"])
            self.assertIn(reason, state["reason"])
            self.assertNotIn("sensitive", state["reason"])
            with self.assertRaisesRegex(ValueError, reason):
                provider.summarize(SAMPLE)
        self.proc.side_effect = subprocess.TimeoutExpired(["swift", "sensitive"], 45)
        self.assertIn("超时", provider.status()["reason"])
        with self.assertRaisesRegex(ValueError, "超时"):
            provider.summarize(SAMPLE)
        self.net.assert_not_called()

    def test_apple_rejects_invalid_responses(self):
        for result in [reply("ok", summary=x) for x in
                       [None, "", "incomplete", "字" * 2100, "测试\0", "<think>内部</think>"]]+[
            SimpleNamespace(returncode=1, stdout=b"sensitive"),
            SimpleNamespace(returncode=0, stdout=b"{broken"),
            reply("ready"), reply("unknown"),
        ]:
            self.proc.return_value = result
            with self.assertRaises(ValueError) as cm:
                provider.summarize(SAMPLE)
            self.assertNotIn("sensitive", str(cm.exception))
        self.net.assert_not_called()

    def test_apple_rejects_cache_and_helper_symlinks(self):
        target = self.root / "untrusted"
        target.mkdir()
        (self.root / ".local").symlink_to(target)
        self.assertFalse(provider.status()["ready"])
        self.assertEqual(list(target.iterdir()), [])
        self.source.unlink()
        self.source.symlink_to(target)
        self.assertFalse(provider.status()["ready"])
        self.proc.assert_not_called()

    def test_chosen_ollama_is_verified_locally(self):
        info = {"details": {"format": "gguf"}, "model_info": {"general.architecture": "model"}}
        os.environ["CHATRADAR_MODEL"] = "local:1b"
        self.net.side_effect = [info, info, {"done": True, "response": SUCCESS}]
        self.assertEqual(provider.status(), {"ready": True, "provider": "Ollama", "reason": ""})
        self.assertEqual(provider.summarize(SAMPLE), SUCCESS)
        self.assertEqual([c.args[0] for c in self.net.call_args_list],
                         ["/api/show", "/api/show", "/api/generate"])
        self.proc.assert_not_called()

    def test_remote_ollama_or_bad_configuration_never_switches_provider(self):
        os.environ["CHATRADAR_MODEL"] = "fake:cloud"
        self.assertFalse(provider.status()["ready"])
        self.net.assert_not_called()
        os.environ["CHATRADAR_MODEL"] = "apparently-local"
        self.net.return_value = {"remote_host": "https://example.invalid",
                                 "details": {"format": "gguf"}, "model_info": {"a": 1}}
        self.assertFalse(provider.status()["ready"])
        with self.assertRaises(ValueError):
            provider.summarize(SAMPLE)
        self.assertEqual([c.args[0] for c in self.net.call_args_list], ["/api/show", "/api/show"])
        self.net.side_effect = ValueError("sensitive")
        self.assertNotIn("sensitive", provider.status()["reason"])
        self.proc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
