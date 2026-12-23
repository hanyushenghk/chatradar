"""Local application facade. Snapshot transactions and worker cancellation share one owner."""

from datetime import datetime
import sys
import threading

import ai
import recognition
import webhook

from . import inbox, reports, views
from .contracts import SPACES, Invalid, require, stamp
from .domain import clean_patch, fresh, merge_events, messages_for
from .imports import commit_import, failure, prepare, validate_batch
from .storage import SnapshotRepository


class Store:
    """All writers share one lock. No uncommitted changes escape a failed write."""
    def __init__(self, root, now=datetime.now):
        self._repository = SnapshotRepository(root)
        self.root = self._repository.root
        self.files = self._repository.files
        self.now = now
        self.lock = threading.RLock()
        self._digesting = threading.Lock()
        self.observed = {}
        self._recognizing = threading.Lock()
        self._generation = 0
        self._watch_revision = 0
        self.hook = webhook.configured()

    def _load(self, space):
        return self._repository.load(space, self.hook)

    def _save(self, space, state):
        self._repository.save(space, state)

    def state(self, space, day=None):
        with self.lock:
            data = self._load(space)
            now = self.now()
        return views.workspace(space, data, now.date(), day, self.hook is not None)

    def preferences(self, space, patch):
        with self.lock:
            data = self._load(space)
            cleaned = clean_patch(space, patch)
            if "receive" in cleaned:
                if cleaned["receive"]:
                    require(self.hook is not None, "请先在服务端完整配置 WhatsApp 授权群")
                    data["receiveScope"] = self.hook.scope
                else:
                    data.pop("receiveScope", None)
            prefs = data["prefs"]
            filters_changed = "exclude" in cleaned and cleaned["exclude"] != prefs["exclude"]
            watch_keys = ("watch", "watchAudio", "watchImage")
            old_watch = tuple(prefs[k] for k in watch_keys)
            prefs.update(cleaned)
            if not prefs["watch"]:
                require(not (cleaned.get("watchAudio") or cleaned.get("watchImage")), "请先开启目录收件。")
                prefs.update(watchAudio=False, watchImage=False)
            if old_watch != tuple(prefs[k] for k in watch_keys):
                self._watch_revision += 1
            if not prefs["schedule"]:
                require(not cleaned.get("autoDigest"), "请先开启定时站内日报")
                prefs["autoDigest"] = False
            if not prefs["autoDigest"] or filters_changed:
                # An outstanding result can only commit against its original job token.
                for report in data["reports"]:
                    if report.get("digestPending"):
                        reports.cancel_digest(report, "偏好已更改，已取消本期自动摘要。")
            if space == "personal" and not data["prefs"]["watch"]:
                self.observed = {}
            reports.create_due(space, data, self.now())
            self._save(space, data)
            return {"prefs": data["prefs"]}

    def receiving(self):
        with self.lock:
            return self.hook is not None and self._load("personal")["prefs"]["receive"]

    def receive(self, rows, ignored):
        with self.lock:
            data = self._load("personal")
            # Recheck under the write lock in case clear/pause raced the HTTP read.
            if not data["prefs"]["receive"]:
                return None
            result = merge_events(data, rows, ignored)
            if result["added"]:
                data["lastAt"] = data["lastImport"] = stamp(self.now())
                self._save("personal", data)
            return result

    def demo_event(self, space, action):
        require(space == "demo" and action in ("receive", "reset"), "仅支持演示空间模拟或重置收件")
        with self.lock:
            data = self._load("demo")
            now = self.now()
            day = str(now.date())
            if action == "reset" or data.get("demoDate") != day:
                removed = {msg["id"] for msg in data["messages"]}
                data["prefs"]["done"] = [i for i in data["prefs"]["done"] if i not in removed]
                data["messages"] = []
                data.pop("demoDate", None)
            rows, ignored = ([], 0) if action == "reset" else webhook.simulate(now)
            result = merge_events(data, rows, ignored)
            if rows:
                data["demoDate"] = day
            self._save("demo", data)
            return dict(result, ids=[m["id"] for m in rows], date=day)

    def add(self, space, files):
        validate_batch(space, files)
        use_media = any(recognition.enabled(x) for x in files)
        if use_media:
            require(self._recognizing.acquire(blocking=False), "另一批附件正在识别，请稍后重试。")
        try:
            with self.lock:
                token = self._generation
                batch = recognition.Batch(self._load(space)["messages"],
                                           lambda: self._generation == token) if use_media else None
            parsed = prepare(files, batch)
            return self._save_import(space, parsed, token)
        finally:
            if use_media:
                self._recognizing.release()

    def _save_import(self, space, parsed, token):
        with self.lock:
            require(self._generation == token, "个人空间已清空，本批导入已取消。")
            data = self._load(space)
            now = self.now()
            results, latest = commit_import(data, parsed, now)
            if latest:
                self._save(space, data)
            fallback = data["messages"][-1]["at"][:10] if data["messages"] else str(now.date())
            return dict(results=results, date=latest or fallback)

    def clear(self, space, confirm):
        require(space == "personal" and confirm is True, "请确认清空个人空间")
        with self.lock:
            self._save(space, fresh(space))
            self._generation += 1
            self._watch_revision += 1
            self.observed = {}
        return {"ok": True}

    def summarize(self, space, ids):
        require(isinstance(ids, list) and 1 <= len(ids) <= 100
                and all(isinstance(i, str) and 0 < len(i) <= 256 for i in ids), "请选择 1 至 100 条消息")
        require(ai.enabled(), "本机模型未启用，仍可查看规则摘要")
        with self.lock:
            messages = messages_for(space, self._load(space), self.now().date())
        selected = set(ids)
        evidence = [m for m in messages if m["id"] in selected]
        require(len(evidence) == len(selected), "选取的消息不存在，请刷新")
        try:
            return {"summary": ai.summarize(evidence)}
        except ValueError as exc:
            raise Invalid(str(exc)) from None
        except Exception:
            raise Invalid("本机模型暂不可用，仍可查看规则摘要") from None

    def _run_digest(self, space):
        with self.lock:
            data = self._load(space)
            if not data["prefs"]["autoDigest"]:
                return
            report = next((r for r in data["reports"] if r.get("digestPending")), None)
            if report is None:
                return
            job = report.get("_digestJob")
            if not job or job.get("started"):
                # A process stopped mid-inference or the result couldn't be saved.
                # Don't repeatedly run a costly model for this issue.
                reports.cancel_digest(report, "上次生成中断。")
                self._save(space, data)
                return
            job["started"] = True
            self._save(space, data)

        # No lock during model inference. Revalidate the job token on the latest snapshot.
        result, failure_message = reports.generate_digest(space, data, report)
        with self.lock:
            current = self._load(space)
            if reports.finish_digest(current, job["token"], result, failure_message):
                self._save(space, current)

    def _run_digest_queue(self, spaces):
        try:
            for space in spaces:
                try:
                    self._run_digest(space)
                except Exception:
                    print(f"{space} 自动摘要保存失败，请检查数据目录。", file=sys.stderr)
        finally:
            self._digesting.release()

    def _watch_files(self):
        # Reserve the batch before scanning. If manual recognition is running,
        # wait for the next poll instead of marking files as read.
        if not self._recognizing.acquire(blocking=False):
            return
        try:
            with self.lock:
                data = self._load("personal")
                if not data["prefs"]["watch"]:
                    return
                token = self._watch_revision
                try:
                    self.observed, items, rows, changed = inbox.scan(self.files, self.observed, data)
                except OSError:
                    self.observed = {}
                    data["prefs"].update(watch=False, watchAudio=False, watchImage=False)
                    inbox.record(data, [failure("inbox", "收件目录不可用，已停止接收")], self.now())
                    self._save("personal", data)
                    return
                if not (items or rows or changed):
                    return
            # Recognition can be slow, so do not hold the state lock across it.
            batch = recognition.Batch(data["messages"], lambda: self._watch_revision == token) if any(
                recognition.enabled(x) for x in items) else None
            prepared = prepare(items, batch)
            with self.lock:
                if token != self._watch_revision:
                    return
                current = self._load("personal")
                current["seen"] = data["seen"]
                now = self.now()
                if prepared:
                    rows.extend(commit_import(current, prepared, now)[0])
                if rows:
                    inbox.record(current, rows, now)
                self._save("personal", current)
        finally:
            self._recognizing.release()

    def tick(self, *, background=False):
        pending = []
        for space in SPACES:
            try:
                if self._tick_space(space):
                    pending.append(space)
            except Exception:
                # Leave a failed snapshot intact. The other space still gets its turn.
                print(f"{space} 定时处理失败，请检查数据目录。", file=sys.stderr)
        if pending and self._digesting.acquire(blocking=False):
            if background:
                try:
                    threading.Thread(target=self._run_digest_queue, args=(pending,), daemon=True).start()
                except RuntimeError:
                    self._digesting.release()
            else:
                self._run_digest_queue(pending)

    def _tick_space(self, space):
        if space == "personal":
            self._watch_files()
        with self.lock:
            data = self._load(space)
            now = self.now()
            if reports.create_due(space, data, now):
                self._save(space, data)
            return data["prefs"]["autoDigest"] and any(r.get("digestPending") for r in data["reports"])
