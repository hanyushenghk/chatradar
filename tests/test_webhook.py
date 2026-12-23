"""Local HTTP replay; only fictional events and temporary directories are used."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.client import HTTPConnection
import hmac
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import server
import webhook


ENV = {
    "CHATRADAR_WA_APP_SECRET": "test-only-signing-value",
    "CHATRADAR_WA_VERIFY_TOKEN": "test-only-verify-value",
    "CHATRADAR_WA_WABA_ID": "101",
    "CHATRADAR_WA_PHONE_NUMBER_ID": "202",
    "CHATRADAR_WA_GROUPS": '{"group-a":"学习交流","group-b":"讨论二组"}',
}
TOKEN = ENV["CHATRADAR_WA_VERIFY_TOKEN"]
SECRET = ENV["CHATRADAR_WA_APP_SECRET"]
NOW = datetime(2026, 12, 23, 10, 12, 15)


def text(mid="wamid.A", day=NOW, group="group-a", content="你好，收到！"):
    return {"from": "15550009999", "group_id": group, "id": mid,
            "timestamp": str(int(day.timestamp())), "type": "text", "text": {"body": content}}


def payload(*messages, phone="202", account="101"):
    change = {"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15551119999", "phone_number_id": phone},
        "contacts": [{"profile": {"name": "敏感名称"}, "wa_id": "15550009999"}],
        "messages": list(messages)}}
    data = {"object": "whatsapp_business_account", "entry": [{"id": account, "changes": [change]}]}
    return json.dumps(data, ensure_ascii=False, indent=2).encode()


def signed(raw):
    return "sha256=" + hmac.digest(SECRET.encode(), raw, "sha256").hex()


class IntakeTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, ENV)
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory()
        self.folder = Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.now = NOW
        self.s = server.Store(tmp.name, lambda: self.now)
        self.http = server.create_server(self.s, 0)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.http.shutdown)

    def req(self, url, body=None, **headers):
        client = HTTPConnection(*self.http.server_address, timeout=4)
        try:
            if isinstance(body, dict):
                body = json.dumps(body).encode()
            fields = {"Content-Type": "application/json", **headers}
            if url.startswith("/api/"):
                fields.setdefault("X-ChatRadar", "1")
            client.request("GET" if body is None else "POST", url, body, fields)
            res = client.getresponse()
            result = res.read()
            if res.headers.get_content_type() == "application/json":
                result = json.loads(result)
            return res.status, result
        finally:
            client.close()

    def event(self, raw, signature=None, **headers):
        headers["X-Hub-Signature-256"] = signed(raw) if signature is None else signature
        return self.req(webhook.PATH, raw, **headers)

    def enable(self, enabled=True):
        code, _ = self.req("/api/prefs", {"space": "personal", "patch": {"receive": enabled}})
        self.assertEqual(code, 200)

    def test_fail_closed_invalid_config_and_migration(self):
        for key in ENV:
            with patch.dict(os.environ, {key: ""}):
                self.assertIsNone(webhook.configured())
        for groups in ('{}', 'null', '{"a":"x","a":"y"}', '{"a":"x","b":"x"}', '{"a":3}'):
            with patch.dict(os.environ, {"CHATRADAR_WA_GROUPS": groups}):
                self.assertIsNone(webhook.configured())
        state = server.fresh("personal")
        del state["prefs"]["receive"]
        state["prefs"]["keywords"] = ["旧版偏好"]
        self.s._save("personal", state)
        self.assertFalse(self.s.state("personal")["prefs"]["receive"])
        self.enable()
        with patch.dict(os.environ, {"CHATRADAR_WA_WABA_ID": "999"}):
            new = server.Store(self.folder)
            self.assertFalse(new.receiving())
            self.assertEqual(new.state("personal")["prefs"]["keywords"], ["旧版偏好"])
        with patch.dict(os.environ, {"CHATRADAR_WA_APP_SECRET": ""}):
            self.http.store = server.Store(self.folder)
            self.assertEqual(self.event(payload(text()))[0], 404)
            code, _ = self.req("/api/prefs", {"space": "personal", "patch": {"receive": True}})
            self.assertEqual(code, 400)
            self.enable(False)

    def test_challenge_and_control(self):
        path = webhook.PATH + "?" + urlencode({"hub.mode": "subscribe", "hub.challenge": "88776",
                                                "hub.verify_token": TOKEN})
        self.assertEqual(self.req(path)[0], 403)
        self.assertEqual(self.event(payload(text()))[0], 403)
        self.enable()
        self.assertEqual(self.req(path), (200, b"88776"))
        self.assertEqual(self.req(path + "&hub.challenge=1")[0], 403)
        self.assertEqual(self.req(path.replace("88776", "invalid"))[0], 403)
        self.assertEqual(self.req(path.replace(TOKEN, "wrong"))[0], 403)
        self.assertEqual(self.req(path.replace("subscribe", "unsubscribe"))[0], 403)
        self.assertEqual(self.req(path, Host="remote.invalid")[0], 403)
        self.assertEqual(self.req(path, Origin="https://remote.invalid")[0], 403)
        self.assertEqual(self.req("/api/prefs", {"space": "demo", "patch": {"receive": True}})[0], 400)
        self.assertTrue(self.s.state("personal")["intake"]["enabled"])
        self.assertFalse(self.s.state("demo")["intake"]["enabled"])

    def test_header_raw_bytes_and_malformed_events(self):
        self.enable()
        wire = payload(text())
        self.assertEqual(self.req(webhook.PATH, wire)[0], 403)
        for signature in ("", "sha1=bad", "sha256=" + "f"*64, signed(wire + b"\n")):
            self.assertEqual(self.event(wire, signature)[0], 403)
        self.assertEqual(self.event(wire, **{"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.event(wire, **{"Content-Type": "text/plain"})[0], 400)
        for bad in (b"{", b"[]", b"{}", b'{"entry":[],"entry":[],"object":"whatsapp_business_account"}'):
            self.assertEqual(self.event(bad)[0], 400)
        self.assertEqual(self.s.state("personal")["messages"], [])
        self.assertEqual(self.event(wire), (200, {"added": 1, "duplicates": 0, "ignored": 0}))

    def test_only_approved_group_text_and_redaction(self):
        self.enable()
        row = text()
        private = text(mid="hidden", content="私聊内容")
        del private["group_id"]
        bad = [private, dict(row, group_id="unknown"), dict(row, type="image"),
               dict(row, timestamp="-3"), dict(row, group_id=[]), dict(row, text={}), None]
        for wire in (payload(row, account="100"), payload(row, phone="999")):
            self.assertEqual(self.event(wire), (200, {"added": 0, "duplicates": 0, "ignored": 1}))
        self.assertIsNone(self.s.state("personal")["lastImport"])
        wire = payload(*bad, row, row, text(mid="wamid.B", group="group-b"))
        self.assertEqual(self.event(wire), (200, {"added": 2, "duplicates": 1, "ignored": len(bad)}))
        state = self.s.state("personal")
        self.assertEqual(state["intake"]["lastAt"], NOW.isoformat())
        self.assertEqual(state["lastImport"], NOW.isoformat())
        self.assertEqual({m["source"] for m in state["messages"]}, {"whatsapp"})
        self.assertEqual({m["group"] for m in state["messages"]}, {"学习交流", "讨论二组"})
        self.assertNotEqual(state["messages"][0]["sender"], state["messages"][1]["sender"])
        exposed = json.dumps(state, ensure_ascii=False) + (self.folder / "personal.json").read_text()
        for value in ("私聊内容", "敏感名称", "15550009999", "15551119999", SECRET, TOKEN, "wamid.A", "group-a"):
            self.assertNotIn(value, exposed)

    def test_retries_restart_and_late_event(self):
        self.enable()
        wire = payload(text(day=NOW-timedelta(days=1)), text(mid="wamid.B"))
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: self.event(wire), range(8)))
        self.assertEqual(sum(r[1]["added"] for r in replies), 2)
        self.assertEqual(sum(r[1]["duplicates"] for r in replies), 14)
        for day in ("2026-12-22", "2026-12-23"):
            self.assertEqual(self.s.state("personal", day)["brief"]["count"], 1)
        self.http.store = server.Store(self.folder)
        self.assertEqual(self.event(wire)[1]["duplicates"], 2)
        self.assertEqual(self.s.state("personal")["intake"]["lastAt"], NOW.isoformat())

    def test_rollback_on_write_failure_pause_and_clear(self):
        self.enable()
        wire = payload(text())
        with patch.object(server.os, "replace", side_effect=OSError):
            self.assertEqual(self.event(wire)[0], 500)
        self.assertEqual(self.s.state("personal")["messages"], [])
        self.assertEqual(self.event(wire)[1]["added"], 1)
        self.enable(False)
        self.assertEqual(self.event(wire)[0], 403)
        self.enable()
        self.assertEqual(self.event(wire)[1]["duplicates"], 1)
        self.s.clear("personal", True)
        self.assertEqual(self.event(wire)[0], 403)
        self.assertIsNone(self.s.state("personal")["intake"]["lastAt"])
        self.assertFalse(self.s.receiving())
        self.assertEqual(self.s.state("personal")["messages"], [])

    def test_demo_reset_rollover_and_isolation(self):
        def demo(action):
            return self.req("/api/demo-event", {"space": "demo", "action": action})
        self.assertEqual(self.req("/api/demo-event", {"space": "personal", "action": "receive"})[0], 400)
        self.assertEqual(demo("bogus")[0], 400)
        before = self.s.state("demo")
        status, r = demo("receive")
        self.assertEqual(status, 200)
        self.assertEqual([r["added"], r["duplicates"], r["ignored"]], [3, 0, 1])
        self.assertEqual(demo("receive")[1]["duplicates"], 3)
        state = self.s.state("demo")
        self.assertTrue(state["demoActive"])
        self.assertEqual(state["brief"]["count"], before["brief"]["count"]+3)
        topics = [t for t in state["brief"]["topics"] if t["title"]=="多语言商品图批量翻译需求"]
        self.assertEqual(len(topics), 1)
        self.assertEqual(set(topics[0]["ids"]), set(r["ids"]))
        self.assertEqual(len(topics[0]["groups"]), 2)
        self.assertFalse((self.folder / "personal.json").exists())
        self.assertEqual(demo("reset")[1]["ids"], [])
        self.assertEqual(self.s.state("demo")["messages"], before["messages"])
        self.assertEqual(demo("receive")[1]["added"], 3)
        self.now += timedelta(days=1)
        self.assertFalse(self.s.state("demo")["demoActive"])
        self.assertEqual(self.s.state("demo")["brief"]["count"], before["brief"]["count"])
        self.assertEqual(demo("receive")[1]["added"], 3)

    def test_digest_and_progress_routes(self):
        from types import SimpleNamespace
        stub = SimpleNamespace(status=lambda: {"ready": False, "provider": "none", "reason": "fixture"},
                               generate=lambda s: {"ids": [], "total": s["brief"]["count"]})
        with patch.dict("sys.modules", {"digest": stub}):
            self.assertEqual(self.req("/api/model-status")[1]["provider"], "none")
            self.assertEqual(self.req("/api/model-status", **{"X-ChatRadar": "0"})[0], 403)
            query = {"space": "demo", "date": "2026-12-23"}
            self.assertEqual(self.req("/api/digest", query), (200, {"ids": [], "total": 41}))
            self.assertEqual(self.req("/api/digest", dict(query, date="invalid"))[0], 400)
            self.assertEqual(self.req("/api/digest", dict(query, space="invalid"))[0], 400)
            self.assertEqual(self.req("/api/digest", query, **{"X-ChatRadar": "0"})[0], 403)
            with patch.object(stub, "generate", side_effect=ValueError("暂时忙碌")):
                self.assertEqual(self.req("/api/digest", query), (400, {"error": "暂时忙碌"}))
        self.assertEqual(self.req("/progress.html")[0], 200)


if __name__ == "__main__":
    unittest.main()
