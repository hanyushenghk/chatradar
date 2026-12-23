import json
import os
import unittest
from unittest.mock import MagicMock, patch

import ai

LOCAL = {"details": {"format": "gguf"}, "model_info": {"general.architecture": "test"}}
SUCCESS = {"done": True, "response": "有新进展。"}
EVIDENCE = {"sender": "TestSender", "at": "2026-12-21T09:01:00",
            "text": "进展", "id": "secret-id", "group": "ExampleGroup"}


class TestAI(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"CHATRADAR_MODEL": "example:1b"})
        env.start()
        self.addCleanup(env.stop)
        http = patch("ai.http.client.HTTPConnection")
        self.request = http.start()
        self.addCleanup(http.stop)
        self.conn = self.request.return_value

    def reply(self, *items, status=200):
        responses = []
        for item in items:
            reply = MagicMock(status=status)
            reply.read.return_value = item if isinstance(item, bytes) else json.dumps(item).encode()
            responses.append(reply)
        self.conn.getresponse.side_effect = responses

    def test_disabled_or_cloud_tag_does_not_call_service(self):
        for name in ("", "foo:cloud", "Foo-CLOUD", "https://example.invalid", "../model"):
            with self.subTest(name=name), patch.dict(os.environ, {"CHATRADAR_MODEL": name}):
                self.assertFalse(ai.enabled())
                with self.assertRaises(ValueError):
                    ai.summarize([EVIDENCE])
        self.request.assert_not_called()

    def test_direct_local_with_anonymized_fields(self):
        self.reply(LOCAL, SUCCESS)
        self.assertTrue(ai.enabled())
        self.assertEqual(ai.summarize([EVIDENCE]), SUCCESS["response"])
        self.assertEqual(len(self.request.call_args_list), 2)
        for call in self.request.call_args_list:
            self.assertEqual(call.args, ("127.0.0.1", 11434))
            self.assertLess(call.kwargs["timeout"], 40)
        show, generate = self.conn.request.call_args_list
        self.assertEqual(show.args[1], "/api/show")
        self.assertEqual(json.loads(show.args[2]), {"model": "example:1b"})
        self.assertEqual(generate.args[1], "/api/generate")
        data = json.loads(generate.args[2])
        self.assertFalse(data["stream"])
        self.assertIn("进展", data["prompt"])
        for field in ("sender", "id", "group"):
            self.assertNotIn(EVIDENCE[field], data["prompt"])
        self.assertEqual(self.conn.close.call_count, 2)

    def test_refuse_unverified_or_remote_before_sending(self):
        for info in ({}, dict(LOCAL, remote_host="https://example.invalid"),
                     dict(LOCAL, remote_model="remote"), dict(LOCAL, manifests=[{"id": "x"}])):
            self.conn.reset_mock()
            self.reply(info)
            with self.assertRaises(ValueError):
                ai.summarize([EVIDENCE])
            self.assertEqual(self.conn.request.call_count, 1)
            self.assertNotIn("进展".encode(), self.conn.request.call_args.args[2])

    def test_timeout_redirect_and_malformed_responses(self):
        self.conn.getresponse.side_effect = TimeoutError("do not leak")
        with self.assertRaisesRegex(ValueError, "规则摘要") as cm:
            ai.summarize([EVIDENCE])
        self.assertNotIn("do not leak", str(cm.exception))
        self.conn.reset_mock()
        self.reply({}, status=302)
        with self.assertRaises(ValueError):
            ai.summarize([EVIDENCE])
        self.assertEqual(self.conn.request.call_count, 1)
        for reply in (b"bad", b"X" * 1_100_000, {"done": False}, [], {"error": "x"},
                      dict(SUCCESS, response=" "), dict(SUCCESS, done_reason="length")):
            self.reply(LOCAL, reply)
            with self.assertRaises(ValueError):
                ai.summarize([EVIDENCE])

    def test_message_limits(self):
        for messages in ([], [EVIDENCE] * 101, [{}]):
            with self.assertRaises(ValueError):
                ai.summarize(messages)
        self.request.assert_not_called()
        self.reply(LOCAL, SUCCESS)
        self.assertIn("截取", ai.summarize([dict(EVIDENCE, text="字" * 6100)]))
