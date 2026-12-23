"""Loopback HTTP adapter for browser requests and the separate signed webhook."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from urllib.parse import parse_qs, urlsplit

import webhook
from src.contracts import Invalid, MAX_REQUEST, require
from src.http import ROUTES
from .assets import lookup


class Handler(BaseHTTPRequestHandler):
    server_version = "ChatRadar"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        # Paths and query parameters can contain private information.
        pass

    def reply(self, status, value, mime="application/json"):
        if mime == "application/json":
            value = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        if mime == "application/zip":
            self.send_header("Content-Type", mime)
            self.send_header("Content-Disposition", 'attachment; filename="ChatRadar-sample.zip"')
        else:
            self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; "
                         "script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(value)

    def _local(self, api):
        headers = self.headers
        port = self.server.server_port
        host = headers.get("Host")
        if (len(headers.get_all("Host", [])) != 1 or host not in (f"127.0.0.1:{port}", f"localhost:{port}")
                or headers.get_all("Origin", []) not in ([], ["http://" + host])):
            return False
        if api and (headers.get_all("X-ChatRadar", []) != ["1"]
                    or headers.get("Sec-Fetch-Site", "same-origin") not in ("none", "same-origin")):
            return False
        return True

    def _raw_json(self, limit):
        if (len(self.headers.get_all("Content-Type", [])) != 1
                or self.headers.get_content_type() != "application/json"):
            raise Invalid("请求需使用 JSON")
        lengths = self.headers.get_all("Content-Length", [])
        require(len(lengths) == 1 and re.fullmatch("[0-9]{1,12}", lengths[0])
                and "Transfer-Encoding" not in self.headers, "请求长度无效")
        length = int(lengths[0])
        if length > limit:
            return None
        raw = self.rfile.read(length)
        require(len(raw) == length, "请求未完整传输")
        return raw

    def _body(self):
        raw = self._raw_json(MAX_REQUEST)
        if raw is None:
            return None
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError):
            raise Invalid("无效的 JSON") from None
        require(isinstance(body, dict), "请求格式无效")
        return body

    def _whatsapp(self, store, target):
        # Only this exact route accepts events without the browser-only header.
        if not store.hook or target.netloc or target.fragment:
            return self.reply(404, {"error": "路径不存在"})
        if self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            return self.reply(403, {"error": "请求来源无效"})
        if self.command == "GET":
            query = parse_qs(target.query, keep_blank_values=True)
            challenge = store.hook.challenge(query)
            if challenge is None or not store.receiving():
                return self.reply(403, {"error": "回调验证失败"})
            return self.reply(200, challenge, "text/plain")

        raw = self._raw_json(webhook.MAX_BODY)
        if raw is None:
            return self.reply(413, {"error": "回调过大"})
        signatures = self.headers.get_all("X-Hub-Signature-256", [])
        if len(signatures) != 1 or not store.hook.authenticated(raw, signatures[0]):
            return self.reply(403, {"error": "回调验证失败"})
        try:
            rows, ignored = webhook.parse(raw, store.hook)
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "回调格式无效"})
        result = store.receive(rows, ignored)
        if result is None:
            return self.reply(403, {"error": "未启用接收"})
        return self.reply(200, result)

    def _dispatch(self):
        target = urlsplit(self.path)
        path = target.path
        if not self._local(path.startswith("/api/")):
            return self.reply(403, {"error": "请求来源无效"})
        store = self.server.store
        if path == webhook.PATH:
            return self._whatsapp(store, target)

        action = ROUTES.get(self.command, {}).get(path)
        if action is not None:
            if self.command == "POST":
                params = self._body()
                if params is None:
                    return self.reply(413, {"error": "请求超过 48 MiB，请分批导入"})
            else:
                params = parse_qs(target.query, keep_blank_values=True)
            return self.reply(200, action(store, params))

        if self.command == "GET":
            asset = lookup(path)
            if asset:
                file, mime = asset
                return self.reply(200, file.read_bytes(), mime)
        return self.reply(404, {"error": "路径不存在"})

    def do_GET(self):
        try:
            self._dispatch()
        except Invalid as exc:
            self.reply(400, {"error": str(exc)})
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            self.reply(500, {"error": "本机处理失败，请检查数据目录及磁盘空间"})

    do_POST = do_GET


def create_server(store, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    return server
