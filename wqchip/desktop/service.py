# -*- coding: utf-8 -*-
"""本机接口：只听 127.0.0.1，每次启动换一个口令，别的网页和别的电脑调不到。"""

import hmac
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from ..schema import design as D
from . import layer, words
from .core import Say

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 1_000_000
STATIC = {"/": ("panel.html", "text/html; charset=utf-8"), "/help/zh": ("help-zh.html", "text/html; charset=utf-8"),
          "/help/en": ("help-en.html", "text/html; charset=utf-8")}  # fmt: skip
OPEN = ("/api/state", "/api/licence", "/api/update", "/api/lang")  # 没授权码也能调的
POLICY = "default-src 'self' 'unsafe-inline' data: blob:; frame-ancestors 'self'; connect-src 'self'"


def routes(c):
    return {
        "/api/state": lambda q: _state(c.state()),
        "/api/licence": lambda q: c.licence_put(q.get("code")),
        "/api/update": lambda q: c.update(),
        "/api/lang": lambda q: {"lang": c.lang(q["lang"])},
        "/api/key": lambda q: c.ai_key(q["who"], q.get("value")),
        "/api/examples": lambda q: {"rows": c.examples()},
        "/api/example": lambda q: talk(c.example(q["key"])),
        "/api/design": lambda q: talk(c.design(q.get("requirement"))),
        "/api/draft": lambda q: c.draft(q["id"]),
        "/api/confirm": lambda q: talk(c.confirm(q["id"], q.get("person"))),
        "/api/chip": lambda q: c.chip(q["name"]),
        "/api/chip/page": lambda q: c.chip_page(q["name"]),
        "/api/chip/copy": lambda q: c.copy(q["name"]),
        "/api/picture": lambda q: c.picture(q["name"], q["file"]),
        "/api/layout": lambda q: talk(c.layout(q["name"])),
        "/api/export": lambda q: c.export(q["name"]),
        "/api/show": lambda q: c.show_file(q["path"]),
        "/api/blocks": lambda q: {"rows": c.blocks()},
        "/api/job": lambda q: talk(c.jobs.show(q["id"])),
        "/api/job/stop": lambda q: talk(c.jobs.cancel(q["id"])),
        "/api/layer/enable": lambda q: talk(c.layer_enable()),
        "/api/layer/install": lambda q: talk(c.layer_install(q.get("path"))),
        "/api/layer/remove": lambda q: c.layer_remove(),
    }


def _state(s):
    return {**s, "job": talk(s["job"]) if s["job"] else None}


def talk(job):
    """进度和出错给两种语言"""
    return {**job, "step": words.both(job["step"]), "error": words.both(job["error"]) if job["error"] else None}


def make_server(core, port=0, token=None):
    token, table = token or secrets.token_urlsafe(24), routes(core)

    class H(BaseHTTPRequestHandler):
        server_version, sys_version = "WenQuestChip", ""

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, bytes) and ctype.startswith("application/json"):
                ctype = "image/png"
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", POLICY)
            self.end_headers()
            self.wfile.write(data)

        def _no(self, code, why):
            self._send(code, {"error": words.both(why)})

        def _local(self):
            """挡住“把别的域名指到本机”的网页：Host 必须是本机"""
            return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

        def do_GET(self):  # noqa: N802
            where = urlparse(self.path).path
            if where not in STATIC or not self._local():
                return self._no(404, "没有这一页")
            name, ctype = STATIC[where]  # 页面里没有数据，口令在网址 # 后面，不会进请求
            with open(os.path.join(HERE, name), "rb") as f:
                self._send(200, f.read(), ctype)

        def do_POST(self):  # noqa: N802
            if not self._local() or not hmac.compare_digest(self.headers.get("X-WQ-Token", ""), token):
                return self._no(403, "口令不对")
            where = urlparse(self.path).path
            fn = table.get(where)
            if fn is None:
                return self._no(404, "没有这个操作")
            if where not in OPEN and not core.licence()["ok"]:
                return self._no(403, "先填授权码")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAX_BODY:
                    return self._no(413, "内容太大")
                q = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(q, dict):
                    raise ValueError
            except ValueError:
                return self._no(400, "请求不是 JSON 对象")
            try:
                self._send(200, fn(q))
            except (Say, layer.LayerError, D.DesignError) as e:
                self._no(400, str(e))
            except KeyError as e:
                self._no(400, "缺这一项：{}".format(e.args[0]))
            except Exception as e:  # noqa: BLE001 —— 出错写给界面，服务不退出
                if layer.full(e):
                    self._no(400, layer.FULL)
                else:
                    self._no(500, "出错了：{}".format(str(e)[:800]))

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    return srv, token, "http://127.0.0.1:{}/#{}".format(srv.server_address[1], token)
