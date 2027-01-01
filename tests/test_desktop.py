# -*- coding: utf-8 -*-
"""桌面版：本机服务和它做的事。不联网、不调真模型；版图层用假的 wsl.exe。"""

import ast
import errno
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile

import answers as A
import pytest

from wqchip.ai import models
from wqchip.desktop import __main__ as start
from wqchip.desktop import core, layer, service, words

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(core.__file__)


class Client:
    def __init__(self, tmp, monkeypatch, release=None):
        (tmp / "s").mkdir()
        monkeypatch.setenv("FAKE_WSL", str(tmp / "s"))
        monkeypatch.setenv("FAKE_RESULT", os.path.join(core.SAMPLES, "wq-pwm3", "out"))
        for m in models.MODELS.values():
            monkeypatch.delenv(m["key"], raising=False)
        self.pkg = tmp / "包.tar.gz"
        self.pkg.write_bytes(b"package")
        info = {"version": "t-1", "url": "", "size": 7, "sha256": hashlib.sha256(b"package").hexdigest(), "installed": 1}
        lay = layer.Layer(str(tmp / "层"), [sys.executable, os.path.join(HERE, "fake_wsl.py")], info)
        self.core = core.Core(str(tmp / "工作 文件夹"), release, lay)
        self.srv, self.token, self.url = service.make_server(self.core)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def raw(self, method, path, body=b"", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=60)
        c.request(method, path, body, headers)
        r = c.getresponse()
        return r.status, r.read()

    def call(self, op, want=200, /, **q):
        got, body = self.raw("POST", "/api/" + op, json.dumps(q).encode(), **{"X-WQ-Token": self.token})
        assert got == want, body.decode()[:500]
        return json.loads(body)

    def wait(self, job, state="done"):
        for _ in range(1200):
            j = self.call("job", id=job["id"])
            if j["state"] != "running":
                assert j["state"] == state, j["error"]
                return j
            time.sleep(0.1)
        raise AssertionError("太久")


@pytest.fixture
def app(tmp_path, monkeypatch):
    c = Client(tmp_path, monkeypatch)
    yield c
    c.srv.shutdown()


class Fast(A.Stub):
    """替身模型，接口和 models.Model 一样"""

    spent, plan = 0.01, []

    def __init__(self, who, budget, env=None):
        super().__init__(*self.plan)


def test_only_this_computer_with_the_token(app):
    assert app.raw("GET", "/")[0] == 200
    assert app.raw("GET", "/", Host="evil.example")[0] == 404
    assert app.raw("GET", "/api/state")[0] == 404
    assert app.raw("POST", "/api/state", b"{}")[0] == 403
    assert app.raw("POST", "/api/state", b"{}", **{"X-WQ-Token": app.token, "Host": "evil.example"})[0] == 403
    assert app.raw("POST", "/api/nothing", b"{}", **{"X-WQ-Token": app.token})[0] == 404
    assert app.raw("POST", "/api/state", b"[1]", **{"X-WQ-Token": app.token})[0] == 400
    assert app.token not in app.raw("GET", "/")[1].decode()


def test_from_example_to_layout_and_export(app):
    """不要密钥，从例子一路走到版图判定、资料包"""
    assert app.call("state")["layer"]["state"] == "no_layer"
    job = app.call("example", key="half-bridge")
    assert "还没做完" in app.call("example", 400, key="stepper")["error"]["zh"]
    n = app.wait(job)["result"]
    d = app.call("draft", id=n)
    assert d["status"] == "ready" and "单相半桥" in d["page"] and d["example"] == "half-bridge"
    assert "谁确认" in app.call("confirm", 400, id=n, person=" ")["error"]["zh"]
    chip = app.wait(app.call("confirm", id=n, person="测试员"))["result"]
    c = app.call("chip", name=chip)
    assert c["result"] == "unknown" and c["confirmed"]["by"] == "测试员" and c["has_page"] and not c["pictures"]
    assert app.wait(app.call("confirm", id=n, person="又一次"))["result"] == chip + "-2"  # 不覆盖前一颗
    assert "先装版图层" in app.wait(app.call("layout", name=chip), "failed")["error"]["zh"]
    assert "没找到" in app.call("layer/install", 400, path="没有.gz")["error"]["zh"]
    app.wait(app.call("layer/install", path=str(app.pkg)))
    assert app.call("state")["layer"]["state"] == "ready"
    z = app.call("export", name=chip)
    names = zipfile.ZipFile(z["path"]).namelist()
    assert z["result"] == "unknown" and {chip + "/design.yaml", chip + "/verdict.txt", chip + "/ai/record.json"} <= set(names)


def test_layout_through_the_service(app):
    app.wait(app.call("layer/install", path=str(app.pkg)))
    assert "复制" in app.call("layout", 400, name="sample:wq-pwm3")["error"]["zh"]
    name = app.call("chip/copy", name="sample:wq-pwm3")["name"]
    assert app.wait(app.call("layout", name=name))["result"] == "pass"
    c = app.call("chip", name=name)
    assert len(c["items"]) == 19 and "layout-all.png" in c["pictures"] and c["cells"]
    got, png = app.raw("POST", "/api/picture", json.dumps({"name": name, "file": "layout-all.png"}).encode(), **{"X-WQ-Token": app.token})
    assert got == 200 and png[:4] == b"\x89PNG"
    app.call("layer/remove")
    assert app.call("state")["layer"]["state"] == "no_layer"


def test_stop_a_layout(app, monkeypatch):
    app.wait(app.call("layer/install", path=str(app.pkg)))
    name = app.call("chip/copy", name="sample:wq-pwm3")["name"]
    monkeypatch.setenv("FAKE_MODE", "slow")
    job = app.call("layout", name=name)
    app.call("job/stop", id=job["id"])
    assert "Stopped" in app.wait(job, "stopped")["error"]["en"]
    monkeypatch.delenv("FAKE_MODE")
    assert app.call("chip", name=name)["result"] == "unknown"


def test_design_with_a_model(app):
    assert "密钥" in app.call("design", 400, requirement="计数芯片")["error"]["zh"]
    assert "先写" in app.call("design", 400, requirement="  ")["error"]["zh"]
    assert "太长" in app.call("design", 400, requirement="长" * 3000)["error"]["zh"]
    secret = "sk-test-" + "a1" * 12
    assert "不像" in app.call("key", 400, who="deepseek", value="短")["error"]["zh"]
    got = app.call("key", who="deepseek", value=secret)
    assert got["use"] == "deepseek" and secret not in json.dumps(got)
    app.core.model = Fast
    Fast.plan = [{}]
    d = app.call("draft", id=app.wait(app.call("design", requirement="编码器计数芯片，单片机来读"))["result"])
    assert d["status"] == "ask" and {a["key"] for a in d["asks"]} == {"interface", "count_bits"} and "How many bits" in d["asks"][1]["en"]
    d = app.call("draft", id=app.wait(app.call("design", requirement="带 32 KB 内存的控制器"))["result"])
    assert d["status"] == "cannot" and "class=zh" in d["page"]
    for root, _, fs in os.walk(app.core.work):  # 密钥只在密钥文件里
        for f in fs:
            if f != "ai-keys.json":
                assert secret not in open(os.path.join(root, f), encoding="utf-8").read()
    assert app.call("key", who="deepseek", value="")["use"] is None


def test_model_trouble_is_kept_and_said_plainly(app):
    app.call("key", who="deepseek", value="sk-" + "a" * 30)

    class Bad(Fast):
        def design(self, *a):
            raise models.AiError("deepseek 返回 401（密钥不对）")

    app.core.model, Bad.plan = Bad, [{}]
    j = app.wait(app.call("design", requirement="计数芯片"), "failed")
    assert j["error"]["en"] == "deepseek refused the key"
    assert app.call("state")["drafts"][0]["status"] == "failed"
    assert "还没做好" in app.call("confirm", 400, id=app.call("state")["drafts"][0]["id"], person="我")["error"]["zh"]


def test_licence_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "a"))
    monkeypatch.setattr(core.wq_license, "path", lambda: core.wq_license.Path(tmp_path / "a" / "license.txt"))
    c = Client(tmp_path, monkeypatch, "0.1.0")
    assert c.call("state")["licence"]["ok"] is False
    for op in ("examples", "design", "example", "layout", "blocks", "chip"):
        assert "Enter the licence" in c.call(op, 403)["error"]["en"]
    assert "不对" in c.call("licence", 400, code="WQ1.x.y")["error"]["zh"]
    c.srv.shutdown()


def test_nothing_outside_the_work_folder(app):
    for name in ("../designs", "sample:../wqchip", "..", "a/b", ""):
        assert app.call("chip", 400, name=name)
        assert app.call("draft", 400, id=name)
    assert app.call("picture", 400, name="sample:wq-pwm3", file="../../design.yaml")
    assert app.call("example", 400, key="../quadrature")
    assert app.call("show", 400, path=os.path.join(HERE, "answers.py"))


def test_language_and_blocks(app):
    assert app.call("lang", lang="en")["lang"] == "en" and app.call("state")["lang"] == "en"
    assert app.call("lang", 400, lang="fr")
    rows = app.call("blocks")["rows"]
    assert len(rows) == 15 and all(r["title"]["en"] and r["ports"] for r in rows if r["type"] != "clk_reset")


def test_half_written_leftovers_are_cleared(tmp_path, monkeypatch):
    c = Client(tmp_path, monkeypatch)
    left = os.path.join(c.core.chips, ".new-1")
    os.makedirs(left)
    os.makedirs(os.path.join(c.core.drafts, "20260101-000000"))  # 没有 info.json：不算一份
    again = core.Core(c.core.work, lay=c.core.layer)
    assert not os.path.exists(left) and again.list_drafts() == []
    c.srv.shutdown()


def test_every_message_has_english():
    """桌面版自己抛给人看的中文，表里都有英文"""
    for name in ("core.py", "layer.py", "service.py"):
        with open(os.path.join(SRC, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("Say", "LayerError", "Cancelled", "_no", "tell"):
                for s in ast.walk(n):
                    if isinstance(s, ast.Constant) and isinstance(s.value, str) and re.search("[\u4e00-\u9fff]", s.value) and s.value not in ("、",):
                        text = re.sub(r"\{[^}]*\}", "7", s.value)
                        assert words.en(text) != text, (name, s.value)


def test_panel_has_both_languages():
    with open(os.path.join(SRC, "panel.html"), encoding="utf-8") as f:
        s = f.read()
    zh, en = s[s.index("const T={zh:{") : s.index("\nen:{")], s[s.index("\nen:{") : s.index("const $=")]

    def keys(x):
        return set(re.findall(r"[{,\n]\s*([A-Za-z_]\w*):['\"]", x))

    assert keys(zh) == keys(en)
    assert set(re.findall(r'data-[tp]="(\w+)"', s)) <= keys(zh)
    assert "http://" not in s and "https://" not in s  # 界面不从网上取东西


def test_layout_can_start_the_moment_the_layer_is_in(app):
    """装完版图层，进度条一收就点“出版图”：要真的开始跑，不能又弹设置（12-31 安装包验收时碰上）"""
    sync = pytest.importorskip("playwright.sync_api") if not os.environ.get("CI") else __import__("playwright.sync_api").sync_api
    app.call("chip/copy", name="sample:wq-pwm3")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync.Error:
            assert not os.environ.get("CI"), "CI 里要有浏览器"
            pytest.skip("没有浏览器")
        g = b.new_page(viewport={"width": 1380, "height": 880}, locale="zh-CN")
        g.set_default_timeout(20000)
        g.route("**/api/state", lambda r: (time.sleep(0.4), r.continue_()))  # 状态来得慢一点，空档才看得见
        g.goto(app.url)
        g.click("#chips button >> nth=0")
        g.click("#b-set")
        g.fill("#lfile", str(app.pkg))
        g.click("#lay .go")
        g.wait_for_selector("#bar:not([hidden])")
        g.wait_for_selector("#bar", state="hidden")
        g.click(".tools button >> text=重新出版图")
        g.wait_for_selector("#bar:not([hidden])")
        assert not g.locator("#dset[open]").count()
        g.wait_for_selector("#bar", state="hidden")
        assert g.locator("#right summary b.pass").count() == 19
        b.close()


def test_copy_is_all_or_nothing(app, monkeypatch):
    """复制到一半磁盘满了：不留半颗芯片"""
    real, n = shutil.copy2, [0]

    def some(*a, **k):
        n[0] += 1
        if n[0] > 3:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(*a, **k)

    with monkeypatch.context() as m:
        m.setattr(shutil, "copytree", lambda a, b, **k: _tree(a, b, some))
        assert "disk" in json.dumps(app.call("chip/copy", 400, name="sample:wq-pwm3"))
    assert os.listdir(app.core.chips) == []
    assert app.call("chip/copy", name="sample:wq-pwm3")["name"] == "wq-pwm3"


def _tree(a, b, copy):
    os.makedirs(b)
    for f in sorted(os.listdir(os.path.join(a, "rtl"))) + ["design.yaml"] * 4:
        copy(os.path.join(a, f if f == "design.yaml" else "rtl/" + f), b)


def test_chinese_user_name_gets_a_plain_temp_folder(tmp_path, monkeypatch):
    """Icarus Verilog 在 Windows 上认不得中文路径：中文用户名的临时文件夹要换地方（12-31 安装包验收时碰上，例子走不到确认页）"""
    zh = tmp_path / "张 三"
    base = tmp_path / "data"
    zh.mkdir()
    base.mkdir()
    for k in ("TEMP", "TMP", "TMPDIR"):
        monkeypatch.setenv(k, str(zh))
    monkeypatch.setattr(tempfile, "tempdir", None)
    got = start.plain_temp(str(base))
    assert got.startswith(str(base)) and start.plain(got)
    with tempfile.TemporaryDirectory() as d:
        assert d.startswith(got)
    assert os.environ["TEMP"] == got
    assert start.plain_temp(str(base)) is None  # 已经是英文的就不动


def test_tools_in_a_chinese_folder_are_copied_out(tmp_path, monkeypatch):
    """“只给我自己装”会装进 C:\\Users\\张三\\…：工具抄到纯英文的地方再用"""
    monkeypatch.setenv("PATH", "old")
    (tmp_path / "data").mkdir()
    for name in ("张三", "plain"):
        os.makedirs(tmp_path / name / "tools" / "iverilog" / "bin")
    start.own_tools(str(tmp_path / "张三"), str(tmp_path / "data"))
    first = os.environ["PATH"].split(os.pathsep)[0]
    assert first.isascii() and os.path.isdir(first) and first.startswith(str(tmp_path / "data"))
    start.own_tools(str(tmp_path / "plain"), str(tmp_path / "data"))
    assert os.environ["PATH"].startswith(str(tmp_path / "plain"))  # 本来就能用的不抄
