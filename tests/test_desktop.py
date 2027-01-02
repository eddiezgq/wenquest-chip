# -*- coding: utf-8 -*-
"""桌面版：本机服务和它做的事。不联网、不调真模型；版图层用假的 wsl.exe。"""

import ast
import errno
import hashlib
import http.client
import importlib.util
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
from wqchip.desktop import core, layer, problems, service, words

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
    assert len(rows) == 16 and all(r["title"]["en"] and r["ports"] for r in rows if r["type"] != "clk_reset")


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


def test_panel_shows_the_restart_state(app):
    s = open(os.path.join(SRC, "panel.html"), encoding="utf-8").read()
    for state in layer.NOT_YET:
        assert len(re.findall(r"\b{}:'".format(state), s)) == 2, state  # 中英各一句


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
        g.evaluate("document.getElementById('step').textContent='上一次的'")
        g.click("#b-set")
        g.fill("#lfile", str(app.pkg))
        g.click("#lay .go")
        g.wait_for_selector("#bar:not([hidden])")
        assert g.inner_text("#step") != "上一次的"  # 新的一件事，进度条不能还写着上一件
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


# 这些不会报给人当毛病看：名字、数字的写法、给模型的说明、演示里看到了什么（确认页另有英文）
NOT_PROBLEMS = {
    "7 到现在出了 7 个脉冲", "7 变成 7", "7 是 7", "7 来 7 个脉冲，周期 7 拍", "AI 起草，未经硅验证，未流片；等人确认",
    "SKY130 工艺库给 LibreLane 的默认值", "一致", "万", "两", "串口发出 ", "主控把 7 写成 7", "主控读 7，得到 7", "乱给输入", "事件不丢",
    "代码不是由 design.yaml 生成的那份，重新生成", "做不了", "做什么", "写", "写什么", "写哪个", "写好", "功能块", "十", "千", "参数", "反",
    "块", "复位，低有效", "复位，低有效 reset, active low", "它的值", "实际跑出来的", "寄存器", "寄存器表", "引脚", "形式验证：块 7 的“7”是7",
    "数据位数", "时钟", "时钟 7 MHz", "时钟 clock", "时钟MHz", "时钟，MHz", "正", "每个地址读回的就是它的字段", "没有 7 这个7",
    "没有的地址读回 0", "没用到的输出：", "没说所以用默认值的", "清除优先", "演示",
    "由 design.yaml 的寄存器表生成。每个字段按自己的种类出端口：读写、只读、固定值、写 1 清除、装入、脉冲。没有的地址读回 0，写了不起作用。",
    "百", "示例值", "第 7 轮：7", "等 7 拍（7 微秒）", "绝对值编码器转到 7", "编码器7转 7 个边沿", "草稿", "要问人", "设计员写的用途（要核对）",
    "读哪个", "输入", "输入引脚", "这时 ", "零一二三四五六七八九", "需求没说，用库里的默认值", "（事件）", "（装入数据）", "（装入脉冲）",
    "，复位以后的值", "：只有写它这个地址才出脉冲", "：只有写它这个地址才变，写什么是什么", "：改得动", "：来事件置 1，写 1 才清，",
}  # fmt: skip


def _said(path):
    """一个文件里会出现的中文句子，空位填 7"""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and re.search("[\u4e00-\u9fff]", n.value):
            yield re.sub(r"\{[^}]*\}", "7", n.value)


def test_every_problem_the_ai_can_leave_has_english():
    """AI 没做成时列出的毛病：切到英文不能还是中文（先前就是）"""
    for name in problems.FILES:
        for text in _said(os.path.join(os.path.dirname(SRC), name)):
            code = text.startswith(("#", "`", "^", "(", "[", "//", " "))  # 生成的代码、认字的格式
            assert code or text in NOT_PROBLEMS or not re.search("[\u4e00-\u9fff]", words.en(text)), (name, text, words.en(text))


@pytest.mark.parametrize("zh, en", [
    ("块 a：kill 写成 9，只能是 0、1", "Block a: kill is 9, it must be one of 0, 1"),
    ("演示第 3 步（expect）：读 ctrl：你说是 1，实际是 2", "Demonstration step 3 (expect): Reading ctrl: expected 1, got 2"),
    ("块 a 的端口 d（数据）：悬空，没写从哪来", "Block a, port d: not connected"),
    ("需求里的“八位（二进制）”没有着落：在 demands 里写明由谁来做",
     "Nothing in the design takes care of “八位（二进制）” from your request"),  # 原话不动
    ("这份记录现在过不了检查，不能确认：块 a：没有接到任何一块；I²C 没有应答",
     "This design no longer passes the checks and cannot be confirmed: Block a: not connected to any block; no I²C acknowledge"),
])  # fmt: skip
def test_problem_inside_a_problem(zh, en):
    assert words.en(zh) == en


def test_failed_design_lists_problems_in_both_languages(app):
    root = os.path.join(app.core.drafts, "20260101-000000")
    core.write(os.path.join(root, "info.json"), {"id": "20260101-000000", "status": "stuck", "requirement": "x"})
    core.write(os.path.join(root, "record.json"), {"problems": ["没有放任何功能块"]})
    assert app.call("draft", id="20260101-000000")["problems"] == [{"zh": "没有放任何功能块", "en": "No blocks were chosen"}]


def test_help_is_up_to_date_and_in_both_languages(app):
    """帮助页是由 docs/帮助 生成的那份；两种语言都能打开，国内版那份不提别家模型"""
    pytest.importorskip("markdown")
    path = os.path.join(os.path.dirname(HERE), "installer", "help", "build.py")
    spec = importlib.util.spec_from_file_location("help_build", path)
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    for p, text in build.files().items():
        with open(p, encoding="utf-8") as f:
            assert f.read() == text, "改了帮助要重新生成：python installer/help/build.py"
        name = os.path.basename(p)
        assert ("claude" in text.lower()) == name.startswith("help-")
        if "en" in name:
            assert not re.search("[\u4e00-\u9fff]", text)
    for lang, word in (("zh", "装版图层"), ("en", "Install the layout layer")):
        status, body = app.raw("GET", "/help/" + lang)
        assert status == 200 and word in body.decode()


def test_examples_in_both_languages(app):
    """英文界面里的例子先前是中文需求。两种话都要有能直接做成的、也有会反问的"""
    got = {"zh": set(), "en": set()}
    for x in app.call("examples")["rows"]:
        assert (x["lang"] == "zh") == bool(re.search("[\u4e00-\u9fff]", x["requirement"]))
        got[x["lang"]].add(app.call("draft", id=app.wait(app.call("example", key=x["key"]))["result"])["status"])
    assert got == {"zh": {"ready", "ask"}, "en": {"ready", "ask"}}


def test_english_words_fit_beside_the_checks(app):
    """英文的 Unknown 比中文的“未知”长，先前压住了检查项的名字（录教程时看出来的）"""
    sync = pytest.importorskip("playwright.sync_api") if not os.environ.get("CI") else __import__("playwright.sync_api").sync_api
    name = app.call("chip/copy", name="sample:wq-pwm3")["name"]
    shutil.rmtree(os.path.join(app.core.chips, name, "out", "layout"))
    app.call("lang", lang="en")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except sync.Error:
            assert not os.environ.get("CI"), "CI 里要有浏览器"
            pytest.skip("没有浏览器")
        g = b.new_page(viewport={"width": 1380, "height": 880}, locale="en-US")
        g.goto(app.url)
        g.click("#chips button >> nth=0")
        g.wait_for_selector("#right summary b.unknown")
        assert g.evaluate("[...document.querySelectorAll('#right summary b')].every(b=>b.scrollWidth<=b.clientWidth)")
        assert g.evaluate("document.documentElement.translate") is False  # 浏览器不该问要不要翻译
        b.close()
