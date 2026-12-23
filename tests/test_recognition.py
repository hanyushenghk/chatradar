"""Local media import lifecycle. Uses only isolated temporary storage and fake codecs."""
from datetime import datetime
import io
import threading
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import server
import digest


def bundle(caption="请回复收到。", marker="<attached: note.opus>", **options):
    text="[2026/12/22, 10:00:00] Q: " + marker + "\n" + caption
    z=io.BytesIO()
    with zipfile.ZipFile(z,"w") as out:
        out.writestr("_chat.txt",text)
        out.writestr("note.opus",b"dummy")
    return dict(name="shop.zip",data=z.getvalue(),**options)


class RecognitionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=server.Store(tmp.name,lambda:datetime(2026,12,23,10))
        proc=patch("recognition.run",return_value="如果支持导出，我愿意付 39 美元。")
        self.run=proc.start()
        self.addCleanup(proc.stop)

    def add(self, item):
        return self.store.add("personal",[item])["results"][0]

    def test_supplement_reuse_and_report(self):
        self.assertEqual(self.add(bundle())["added"],1)
        self.run.assert_not_called()
        before=self.store.state("personal")["messages"][0]
        self.assertEqual(before["text"],"请回复收到。")
        item=bundle(audio=True)
        upgrade=self.add(item)
        self.assertEqual([upgrade[k] for k in ("added","updated","duplicates")],[0,1,0])
        self.assertEqual(self.add(item)["media"]["reused"],1)
        self.assertEqual(self.add(bundle())["duplicates"],1)
        self.run.assert_called_once()
        state=self.store.state("personal")
        msg,=state["messages"]
        self.assertEqual(msg["id"],before["id"])
        self.assertEqual(msg["media"],"audio")
        self.assertNotIn("parts",msg)
        self.assertIn("39 美元",msg["text"])
        with patch.object(digest, "_backend") as get:
            get.return_value.status.return_value=dict(provider="qa",ready=False,reason="未就绪")
            self.store.preferences("personal",{"schedule":True,"autoDigest":True})
            self.store.tick()
        report,=self.store.state("personal")["reports"]
        self.assertIn("商机",report["important"][0]["kinds"])
        self.assertIn("39 美元",report["digest"]["summary"])
        self.assertEqual(report["digest"]["ids"],[before["id"]])

    def test_clear_during_recognition(self):
        started,finish=threading.Event(),threading.Event()
        def wait(*_):
            started.set()
            finish.wait(6)
            return "late"
        self.run.side_effect=wait
        errors=[]
        def worker():
            try:
                self.add(bundle(audio=True))
            except server.Invalid as exc:
                errors.append(str(exc))
        task=threading.Thread(target=worker)
        task.start()
        try:
            self.assertTrue(started.wait(3))
            with self.assertRaises(server.Invalid):
                self.add(bundle(audio=True))
            self.store.clear("personal", True)
        finally:
            finish.set()
            task.join(4)
        self.assertTrue(errors and "清空" in errors[0])
        self.assertFalse(self.store.state("personal")["messages"])

    def test_retain_media_amount_and_day(self):
        m=dict(text="请在星期五之前确认报价，预算是2000美元。",media="audio")
        with self.assertRaises(ValueError):
            digest._check("请在星期五之前确认报价。",[m])
        with self.assertRaises(ValueError):
            digest._check("预算是2000美元。",[m])
        self.assertIn("2000美元",digest._extract([m]))
        for text in ("Si funciona, pagaría 29 euros.", "Se funcionar, pagaria 29 euros.",
                     "Je paierais 29 € si possible.", "Wenn es klappt, würde ich 29 Euro zahlen.",
                     "只要能匯出，我願意付費。"):
            self.assertTrue(digest._conditional(dict(text=text)))

    def test_supplement_revokes_pending_and_in_flight_digests(self):
        for running in (False, True):
            self.store.clear("personal",True)
            self.add(bundle())
            self.store.preferences("personal",dict(schedule=True,autoDigest=True,exclude=["PRIVATE"]))
            self.run.return_value="PRIVATE"
            old=self.store.state("personal")["reports"][0]
            self.assertTrue(old["digestPending"])
            def supplement(state=None):
                self.assertEqual(self.add(bundle(audio=True))["updated"],1)
                return dict(summary="obsolete")
            with patch.object(digest,"generate",side_effect=supplement) as model:
                if not running:
                    supplement()
                self.store.tick()
                self.assertEqual(model.call_count, int(running))
            current=self.store.state("personal")
            self.assertFalse(current["brief"].get("important"))
            report=current["reports"][0]
            self.assertNotIn("PRIVATE",str(report))
            self.assertNotIn("digest",report)
            self.assertNotIn("digestPending",report)
            self.assertEqual(report["extracts"],old["extracts"])
            self.assertIn("补充识别",report["digestError"])
            self.assertEqual(report["staleIds"],[current["messages"][0]["id"]])

    def test_supplement_marks_completed_report_sources_stale(self):
        self.add(bundle())
        self.store.preferences("personal",dict(schedule=True,autoDigest=True))
        mid=self.store.state("personal")["messages"][0]["id"]
        frozen=dict(ids=[mid],summary="原始简报")
        with patch.object(digest,"generate",return_value=frozen):
            self.store.tick()
        self.add(bundle(audio=True))
        report=self.store.state("personal")["reports"][0]
        self.assertEqual(report["digest"], frozen)
        self.assertEqual(report["staleIds"], [mid])

    def test_directory_opt_in_disable_and_clear(self):
        with self.assertRaises(server.Invalid):
            self.store.preferences("personal",dict(watchAudio=True))
        self.store.preferences("personal",dict(watch=True,watchAudio=True))
        path=self.store.files/"qa.zip"
        path.write_bytes(bundle()["data"])
        self.store.tick()
        self.store.tick()
        self.store.tick()
        self.run.assert_called_once()
        self.assertEqual(self.store.state("personal")["inbox"][0]["media"]["audio"],1)
        self.store.preferences("personal",dict(watch=False))
        self.assertFalse(self.store.state("personal")["prefs"]["watchAudio"])
        self.store.preferences("personal",dict(watch=True,watchAudio=True))
        self.store.clear("personal",True)
        self.store.tick()
        self.assertFalse(self.store.state("personal")["prefs"]["watchAudio"])
        self.assertFalse(self.store.state("personal")["messages"])

    def test_resilient_failures(self):
        self.run.side_effect=RuntimeError("private data")
        r=self.add(bundle(audio=True))
        self.assertEqual(r["added"],1)
        self.assertEqual(r["media"]["failed"],1)
        self.assertNotIn("private",str(r))
        self.assertTrue(self.add(bundle("",audio=True))["error"])
        self.run.side_effect=None
        self.assertEqual(self.add(bundle(audio=True))["updated"],1)
        standalone=dict(name="sound.wav",data=b"dummy",mediaDate="2026-12-22")
        self.assertTrue(self.add(standalone)["error"])
        self.assertEqual(self.add(dict(standalone,audio=True))["added"],1)
        self.assertEqual(self.add(dict(standalone,audio=True))["duplicates"],1)

    def test_image_and_audio_in_one_message(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as archive:
            archive.writestr("_chat.txt","[22/12/2026, 10:01] Q: <attached: a.png>\n"
                             "<attached: a.opus>\n本周订单")
            archive.writestr("a.png",b"png")
            archive.writestr("a.opus",b"opus")
        item=dict(name="Client.zip",data=out.getvalue(),language="zh")
        self.run.side_effect=lambda kind,*_: "收据 128.50 美元" if kind=="image" else "请回复。"
        self.assertEqual(self.add(item)["added"],1)
        self.run.assert_not_called()
        self.assertEqual(self.add(dict(item,audio=True))["media"]["skipped"],1)
        self.run.assert_called_once_with("audio",b"opus",".opus","zh")
        self.assertEqual(self.add(dict(item,image=True))["media"]["image"],1)
        self.run.assert_called_with("image",b"png",".png","auto")
        self.assertEqual(self.add(dict(item,audio=True,image=True))["media"]["reused"],2)
        self.assertEqual(self.run.call_count,2)
        state=self.store.state("personal")
        single,=state["messages"]
        self.assertEqual(single["mediaKinds"],["audio","image"])
        self.assertEqual(single["text"],"本周订单\n收据 128.50 美元\n请回复。")
        self.assertEqual(state["brief"]["important"][0]["kinds"],["付款","需回复"])

    def test_image_watch_and_limit(self):
        with self.assertRaises(server.Invalid):
            self.store.preferences("personal",dict(watchImage=True))
        self.store.preferences("personal",dict(watch=True,watchImage=True))
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as archive:
            archive.writestr("p.png",b"data")
            archive.writestr("_chat.txt","[22/12/2026, 10:01] Q: <attached: p.png>\n"*41)
        (self.store.files/"test.zip").write_bytes(out.getvalue())
        self.store.tick()
        self.store.tick()
        state=self.store.state("personal")
        self.assertEqual(len(state["messages"]),40)
        self.assertEqual(state["inbox"][0]["media"]["image"],40)
        self.assertEqual(state["inbox"][0]["media"]["skipped"],1)
        self.store.preferences("personal",dict(watch=False))
        self.assertFalse(self.store.state("personal")["prefs"]["watchImage"])


if __name__=="__main__":
    unittest.main()
