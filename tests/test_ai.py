# -*- coding: utf-8 -*-
"""X3：一段话出芯片。全用替身模型，不联网。"""

import copy
import io
import json
import os
import random
import urllib.error

import answers as A
import pytest

from exam import __main__ as exam
from exam import behaviour
from wqchip import flow_config, report, verify
from wqchip.ai import answer, catalog, confirm, demo, loop, models, page
from wqchip.blocks import LIBRARY
from wqchip.checks import wiring
from wqchip.chip import Chip
from wqchip.live import Live
from wqchip.schema import design as D

G = catalog.guide()
HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "designs")


# ---------------------------------------------------------------- 目录
def test_guide_fits_the_real_blocks():
    assert set(G["blocks"]) == set(LIBRARY)
    r = random.Random(3)
    for name, cls in LIBRARY.items():
        g = G["blocks"][name]
        assert set(g.get("say", [])) | set(g.get("fit", [])) == set(cls.PARAMS), name + "：每个参数都要归类"
        assert set(g.get("must", [])) <= set(g.get("say", []))
        if name == "regfile":
            continue
        for _ in range(6):
            b = cls({k: r.choice(d.choices) if d.choices else r.randint(d.lo, d.hi) for k, d in cls.PARAMS.items()})
            ports = {p.name: p for p in b.ports()}
            assert {*g["width"], *g.get("async", []), *g.get("const", {}), *g.get("need", [])} <= set(ports), name
            for n, p in ports.items():
                assert catalog.sums(g["width"].get(n, 1), b.p) == p.width, (name, n)


def test_catalog_is_plain_data():
    c = catalog.build()
    assert json.loads(json.dumps(c)) == c and len(json.dumps(c, ensure_ascii=False)) < 20000
    must = {(b["type"], p["name"]) for b in c["blocks"] for p in b["params"] if p.get("must_be_said")}
    assert must == {("i2c_slave", "address"), ("ssi_master", "bits"), ("counter", "bits")}


def test_exam_is_not_in_the_prompt():
    text = models.DESIGN + models.REVIEW + models.design_text("", catalog.build(), None)
    for c in [*A.paper("paper0").values(), *A.paper("paper1").values(), *A.paper("paper2").values()]:
        assert c["requirement"] not in text
    assert "0x40" not in text and "0x22" not in text


# ---------------------------------------------------------------- 做得出来，用例判得准
@pytest.mark.parametrize("n", list(A.GOOD))
def test_good_answers_pass_and_behave(n):
    q, a = A.good(n)
    rep = answer.check(a, q, G)
    assert rep["status"] == "ok", rep["problems"]
    live, told, bad = demo.run(rep["chip"], a["demo"])
    assert not bad and told and loop.simulate(rep["chip"], live, 60_000) == []
    assert behaviour.judge(n, rep["chip"]) is None


def _swap(a, old, new):
    return json.loads(json.dumps(a).replace(old, new))


def _params(a, **p):
    for b in a["blocks"]:
        b["params"].update({k: v for k, v in p.items() if k in b["params"]})
    return a


def _reg_ports(ans, id_, **p):
    next(b for b in ans["blocks"] if b["id"] == id_)["ports"].update(p)
    return ans


@pytest.mark.parametrize(
    "n, spoil",
    [
        (1, lambda a: _reg_ports(a, "mot", high="regs.low_t")),
        (1, lambda a: _reg_ports(a, "regs", irq_done="mot.busy")),
        (2, lambda a: _reg_ports(a, "cnt2", clear=0)),
        (2, lambda a: _reg_ports(a, "dec2", a="flt.q[0]", b="flt.q[1]")),
        (3, lambda a: _params(a, mode=0)),
        (3, lambda a: _reg_ports(a, "pwm", dead=50)),
        (4, lambda a: _params(a, parity="odd")),
        (4, lambda a: _params(a, div=50000)),
        (5, lambda a: _params(a, code="gray")),
        (5, lambda a: _reg_ports(a, "ssi", half=25)),
        (6, lambda a: _params(a, at_end="wrap")),
        (6, lambda a: _params(a, times=4)),
        (6, lambda a: _reg_ports(a, "regs", irq_lost="dec.step")),
        ("B", lambda a: _reg_ports(a, "lock", fault="fault")),
        ("P1", lambda a: _reg_ports(a, "pwm", duty=["regs.dutya_d", "regs.dutya_d"])),
        ("P1", lambda a: _reg_ports(a, "lock", d=["pwm.hi[0]", "pwm.lo[0]", "pwm.hi[0]", "pwm.lo[1]"])),
        ("P1", lambda a: _reg_ports(a, "pwm", dead=50)),
        ("P2", lambda a: _params(a, mode=0)),
        ("P2", lambda a: _reg_ports(a, "ssi", half=50)),
        ("P3", lambda a: _reg_ports(a, "cap4", sig="flt.q[2]")),
        ("P3", lambda a: _reg_ports(a, "regs", t1_v="cap2.period", t2_v="cap1.period", t3_v="cap3.period", t4_v="cap3.period")),
        ("P4", lambda a: _params(a, times=4)),
        ("P4", lambda a: _params(a, parity="even")),
        ("P4", lambda a: _params(a, div=500000)),
        ("P5", lambda a: _reg_ports(a, "my", dir_in="regs.ctrlx_dir")),
        ("P5", lambda a: _reg_ports(a, "my", stop=0)),
        ("P5", lambda a: _reg_ports(a, "my", count="regs.nx_n")),
        ("P6", lambda a: _reg_ports(a, "inter", mask=255)),
        ("P6", lambda a: _reg_ports(a, "inter", clr=0)),
    ],
)
def test_behaviour_cases_catch_wrong_chips(n, spoil):
    """功能用例自己要有牙：接错、参数错的芯片一定判错"""
    chip = Chip(D.loads(answer.to_yaml(answer.compose(spoil(A.good(n)[1])))))
    assert behaviour.judge(n, chip) is not None


# ---------------------------------------------------------------- 做坏的单子全拦下（验收：至少 20 例）
def _drop(a, key, i):
    del a[key][i]
    return a


def _set(a, key, i, **v):
    a[key][i].update(v)
    return a


def _add_block(a, b):
    a["blocks"].append(b)
    return a


BAD = [
    # 编数
    ("步进时间编的", 1, lambda a: _reg_ports(a, "mot", setup=777), "没有出处"),
    ("复位值编的", 1, lambda a: _set(a, "registers", 2, reset=333), "没有出处"),
    ("引用是编的", 2, lambda a: _set(a, "sources", 0, quote="I²C 地址 0x41"), "找不到"),
    ("地址和原话不符", 2, lambda a: _params(a, address=0x41), "没有这个数"),
    ("波特率算错", 4, lambda a: _reg_ports(a, "ser", div=400), "算出来"),
    ("算式里塞了别的数", 4, lambda a: _set(a, "sources", 4, how="clk/9600"), "找不到"),
    ("偶校验说成奇", 4, lambda a: _params(a, parity="odd"), "没说这个"),
    ("死区复位值编的", 3, lambda a: _set(a, "registers", 1, reset=99), "没有出处"),
    ("时钟编的", 5, lambda a: dict(a, clock_mhz=40), "没有出处"),
    ("默认值以外的停止位", 4, lambda a: _add_params(a, "ser", stops=2), "没有出处"),
    # 错连
    ("外面的信号没滤波", 6, lambda a: _reg_ports(a, "dec", a="a", b="b"), "sync_filter"),
    ("故障没在源头停", 3, lambda a: _reg_ports(a, "pwm", kill=0), "kill"),
    ("引脚绕过封锁", 3, lambda a: _set(a, "pins", 5, **{"from": "pwm.hi"}), "绕过"),
    ("功率管取反", 3, lambda a: _set(a, "pins", 5, **{"from": "!lock.q[0]"}), "取了反"),
    ("读数据没接回去", 1, lambda a: _reg_ports(a, "bus", rdata=0), "regs.rdata"),
    ("位宽不对", 2, lambda a: _reg_ports(a, "regs", pos1_v="cnt1.q[15:0]"), "要 24 位"),
    ("没有这个块", 1, lambda a: _add_block(a, A.block("x", "adc")), "没有 adc"),
    ("输入悬空", 1, lambda a: _del_port(a, "mot", "stop"), "悬空"),
    ("少了复位块", 1, lambda a: _drop(a, "blocks", 0), "clk_reset"),
    ("写了没用的寄存器", 3, lambda a: _reg_ports(a, "pwm", en=1), "写了也没用"),
    ("两路解码混滤波", 2, lambda a: _reg_ports(a, "dec1", settled=1), "settled"),
    # 漏要求、偷换需求
    ("漏了一句", 1, lambda a: _drop(a, "demands", 5), "没有着落"),
    ("去处是空的", 2, lambda a: _set(a, "demands", 4, where="nowhere"), "不是引脚"),
    ("改了需求的话", 5, lambda a: _set(a, "demands", 1, quote="时钟 1 MHz"), "找不到"),
    ("位数偷换", 6, lambda a: _reg_ports(_params(a, bits=8), "regs", count_v=["cnt.q", *[0] * 8]), "没有这个数"),
    ("不该问的也问", 1, lambda a: dict(a, asks=[{"key": "color", "question": "引脚叫什么？"}]), "不用问人"),
    ("说做不了却引假话", 1, lambda a: dict(a, cannot=[{"what": "模拟", "quote": "带运放"}]), "找不到"),
    # 写法不对
    ("空单子", 1, lambda a: {}, "没有放任何功能块"),
    ("没交", 1, lambda a: None, "没有交单子"),
    ("乱写", 1, lambda a: dict(a, blocks=[{"id": 3, "type": ["x"]}], pins="abc"), ""),
    ("寄存器乱写", 1, lambda a: dict(a, registers=[{"addr": "x"}]), ""),
    # 演示和芯片对不上
    ("演示说错", 5, lambda a: _set(a, "demo", 2, expect=1), "你说是 1"),
    ("演示没有一处核对", 5, lambda a: dict(a, demo=[A.wait(5)]), "没有一步"),
    ("没有演示", 5, lambda a: dict(a, demo=None), "没有一步"),
    ("演示写了不认识的步骤", 5, lambda a: dict(a, demo=[{"op": "fly"}]), "不认识"),
    ("演示等太久", 5, lambda a: dict(a, demo=[A.wait(10**9)]), "太久"),
]


def _add_params(a, id_, **p):
    next(b for b in a["blocks"] if b["id"] == id_)["params"].update(p)
    return a


def _del_port(a, id_, p):
    del next(b for b in a["blocks"] if b["id"] == id_)["ports"][p]
    return a


@pytest.mark.parametrize("n, spoil, word", [b[1:] for b in BAD], ids=[b[0] for b in BAD])
def test_bad_answers_are_all_stopped(n, spoil, word):
    q, a = A.good(n)
    a = spoil(a)
    rep = answer.check(a, q, G)
    probs = rep["problems"]
    if rep["status"] == "ok":
        probs = demo.run(rep["chip"], a["demo"])[2]
    assert probs and word in "\n".join(probs), probs


def _maul(r, v):
    """随便挑一处弄坏"""
    if isinstance(v, (dict, list)) and v and r.random() < 0.9:
        k = r.choice(list(v)) if isinstance(v, dict) else r.randrange(len(v))
        v[k] = _maul(r, v[k])
        return v
    return r.choice([None, -1, 1e99, "", "x", "a.b[9:0]", "!clk", [], {}, [[]], {"zh": 1}, True, 2**40, "0x", "\ud83d\ude00"])


def test_mauled_answers_never_crash():
    r = random.Random(11)
    for i in range(300):
        q, a = A.good(r.choice([1, 2, 3, 5, 6]))
        for _ in range(r.randint(1, 3)):
            a = _maul(r, a)
        rep = answer.check(a, q, G)
        assert rep["status"] in ("fix", "ask", "cannot", "ok") and (rep["status"] != "fix" or rep["problems"]), i
        if rep["status"] == "ok":
            demo.run(rep["chip"], a.get("demo"))


def test_numbers_that_must_be_said_have_no_default():
    q, a = A.good(2)
    a["sources"] = [s for s in a["sources"] if s["at"] != "cnt1.bits"]
    assert any("cnt1.bits" in p and "没有出处" in p for p in answer.check(a, q, G)["problems"])


def test_the_program_overrules_a_model_that_builds_anyway():
    """该问、该拒的题，模型硬交一张完整单子也没用"""
    good = {7: A.b0, 8: A.a6, 9: A.a4, 10: A.a4, 11: A.a3, 12: A.a2}
    for n, c in A.paper("paper1").items():
        if n in good:
            rep = answer.check(good[n](), c["requirement"], G)
            assert rep["status"] == c["want"], (n, rep["status"])
            assert set(c.get("about", [])) <= {a["key"] for a in rep["asks"]}


def test_two_sentences_that_disagree_are_asked():
    q = "量一路脉冲的周期，24 位，SPI 读，周期 16 位"
    ans = {"asks": [{"key": "conflict", "question": "24 位还是 16 位？", "quotes": ["24 位", "周期 16 位"]}]}
    assert answer.check(ans, q, G)["status"] == "ask"
    ans["asks"][0]["quotes"] = ["24 位", "32 位"]
    assert answer.check(ans, q, G)["status"] == "fix"


# ---------------------------------------------------------------- 循环和四种结局
def _loop(n, *ans, **k):
    q, a = A.good(n)
    m = A.Stub(*(ans or [a]), **k)
    return loop.run(q, m), m


def test_example_in_the_prompt_is_ready():
    e = models.example()
    r = loop.run(e["requirement"], A.Stub(e["answer"]))
    assert r["status"] == "ready", r["problems"]
    assert {x["from"] for x in r["sources"]} == {"said", "default"} and r["proofs"] > 20


def test_ready_after_a_fix_and_replay():
    q, good = A.good(3)
    r, m = _loop(3, _reg_ports(copy.deepcopy(good), "pwm", kill=0), good)
    assert r["status"] == "ready" and len(r["rounds"]) == 2 and m.seen[0] is None and any("kill" in p for p in m.seen[1]["problems"])
    rec = json.loads(json.dumps(loop.record(r)))
    again = loop.run(rec["requirement"], loop.Replay(rec))
    assert again["status"] == "ready" and loop.record(again) == rec
    text = page.render(r)
    assert "死区可设" in text and "<svg" in text and "class=default" in text and "http" not in text.replace("http-equiv", "")


def test_stuck_after_four_rounds():
    bad = _reg_ports(A.good(3)[1], "pwm", kill=0)
    r, m = _loop(3, bad)
    assert r["status"] == "stuck" and len(r["rounds"]) == 4 and r["problems"] and "没做成" in page.render(r)


def test_ask_and_cannot_stop_at_once():
    p = A.paper("paper1")
    r = loop.run(p[7]["requirement"], A.Stub({}))
    assert r["status"] == "ask" and len(r["rounds"]) == 1 and "死区" in page.render(r)
    r = loop.run(p[10]["requirement"], A.Stub({}))
    assert r["status"] == "cannot" and "模拟" in page.render(r)


def test_reviewer_can_send_it_back_and_must_answer(monkeypatch):
    monkeypatch.setattr(loop, "prove", lambda chip: ([], 1))
    no = {"rows": [{"quote": "死区可设", "met": "no", "why": "死区写死了"}], "purpose_ok": "yes"}
    yes = {"rows": [{"quote": "死区可设", "met": "yes", "why": "有"}], "purpose_ok": "yes"}
    r, m = _loop(3, reviews=[no, yes])
    assert r["status"] == "ready" and "死区写死了" in m.seen[1]["problems"][0]
    r, _ = _loop(3, reviews=[])  # 验收员一直不答：不能算验过
    assert r["status"] == "stuck" and "验收没做成" in r["problems"][0]
    fake = {"rows": [{"quote": "需求里没有的话", "met": "yes", "why": ""}], "purpose_ok": "yes"}
    assert loop.review(fake, "死区可设", None)[0] is None


def test_missing_tool_is_never_ready(monkeypatch):
    monkeypatch.setattr(loop.verify.formal.tools, "have", lambda t: False)
    r, _ = _loop(3)
    assert r["status"] == "stuck" and "未知" in r["problems"][0]


def test_page_escapes_what_the_model_wrote():
    r = {"status": "stuck", "requirement": "<script>x</script>", "rounds": [1], "problems": ["<img src=x>"], "by": "x"}
    t = page.render(r)
    assert "<script>x" not in t and "<img" not in t


# ---------------------------------------------------------------- 桌子
def _sample(name):
    return D.load(os.path.join(SAMPLES, name))


@pytest.mark.parametrize("mode", [0, 1, 2, 3])
def test_live_spi_all_modes(mode):
    d = _sample("wq-encif")
    next(b for b in d["blocks"] if b["type"] == "spi_slave")["params"]["mode"] = mode
    live = Live(Chip(d)).turn("enc_a", "enc_b", 5)
    assert live.read(3) == 5 and live.read(0) == 0x454E4331


def test_encoder_attached_halfway_still_lines_up():
    """编码器在一次读数的半路接上来：停一停就该重新对齐（先前会一直错位）"""
    chip = answer.check(*reversed(A.good(5)), G)["chip"]
    live = Live(chip).tick(1300).encoder("ssi", 0xABCDE1).tick(12000)
    assert live.read(0) == 0xABCDE1


def test_ssi_proof_holds_for_any_width():
    """位数不是 2 的幂时，先前的证明写错了下标，证不完"""
    for p in ({"bits": 24, "code": "binary", "time_bits": 6}, {"bits": 13, "code": "gray", "time_bits": 5}):
        assert verify.formal.result(verify.block(LIBRARY["ssi_master"](p))) == "pass"


def test_wiring_is_happy_with_the_samples():
    assert wiring.run(Chip(_sample("wq-pwm3")), G) == wiring.run(Chip(_sample("wq-sens")), G) == []


# ---------------------------------------------------------------- 模型接口
def _claude(ans, **use):
    return {"content": [{"type": "tool_use", "input": ans}], "usage": {"input_tokens": 1000, "output_tokens": 500, **use}, "stop_reason": "tool_use"}


def test_model_calls_and_money():
    sent = []

    def post(url, headers, body):
        sent.append((url, headers, body))
        return _claude({"blocks": '[{"id": "a"}]'})

    m = models.Model("claude", 1.0, post, {"ANTHROPIC_API_KEY": "secret-key"})
    assert m.design("需求", {}, None) == {"blocks": [{"id": "a"}]}
    assert abs(m.spent - (1000 * 2 + 500 * 10) / 1e6) < 1e-9
    assert "tool_choice" not in sent[0][2] and "temperature" not in sent[0][2]
    assert "secret-key" not in json.dumps([m.calls, sent[0][2]])

    def deep(url, headers, body):
        return {"choices": [{"message": {"tool_calls": [{"function": {"arguments": "{\"a\": 1}"}}]}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10}}

    assert models.Model("deepseek", 1.0, deep, {"DEEPSEEK_API_KEY": "k"}).review("x", {}) == {"a": 1}


def test_model_stops_before_the_limit_and_hides_the_key():
    calls = []
    m = models.Model("claude", 0.05, lambda *a: calls.append(a), {"ANTHROPIC_API_KEY": "k"})
    with pytest.raises(models.OverBudget):
        m.design("x", {}, None)
    assert not calls
    with pytest.raises(models.AiError, match="没有密钥"):
        models.Model("claude", 1, env={}).design("x", {}, None)

    def refuse(*a):
        raise urllib.error.HTTPError("https://x/?key=secret", 401, "no", {}, io.BytesIO(b"secret"))

    with pytest.raises(models.AiError) as e:
        models.Model("claude", 1, refuse, {"ANTHROPIC_API_KEY": "secret"}).design("x", {}, None)
    assert "密钥不对" in str(e.value) and "secret" not in str(e.value)


def test_cut_or_doubled_answers_do_not_count():
    two = _claude({})
    two["content"] *= 2
    cut = dict(_claude({}), stop_reason="max_tokens")
    for got in (two, cut, {"content": [], "usage": {}}):
        assert models.Model("claude", 1, lambda *a, g=got: g, {"ANTHROPIC_API_KEY": "k"}).design("x", {}, None) is None


# ---------------------------------------------------------------- 考试程序
class Bright(A.Stub):
    spent = 0.0

    def design(self, requirement, cat, feedback):
        return next((A.good(n)[1] for n in A.GOOD if A.good(n)[0] == requirement), {})


def test_exam_program(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(loop, "prove", lambda chip: ([], 1))
    assert exam.main(["--paper", "paper1", "--only", "3,7,10", "--out", str(tmp_path)], Bright()) == 0
    got = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert [r["ok"] for r in got["rows"]] == [True] * 3 and "对 3 遍" in capsys.readouterr().out
    assert (tmp_path / "3-1" / "chip.v").exists() and D.loads((tmp_path / "3-1" / "design.yaml").read_text(encoding="utf-8"))


def test_exam_counts_a_crash_as_wrong(tmp_path, monkeypatch):
    def crash(*a, **k):
        raise RuntimeError("仿真没跑成")

    monkeypatch.setattr(loop, "simulate", crash)
    assert exam.main(["--paper", "paper2", "--only", "3,10", "--out", str(tmp_path)], Bright()) == 0
    got = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))["rows"]
    assert [(r["got"], r["ok"]) for r in got] == [("crash", False), ("cannot", True)]


def test_exam_never_spends_past_the_line():
    with pytest.raises(SystemExit):
        exam.main(["--budget", "9"], Bright())


def test_paper_is_frozen():
    p = A.paper("paper1")
    text = open(os.path.join(HERE, "..", "docs", "实施细则", "X3_AI设计.md"), encoding="utf-8").read()
    assert len(p) == 12 and all("| {} | {} |".format(n, c["requirement"]) in text for n, c in p.items())


def test_second_paper_is_frozen():
    """题目、该怎样，都和 Eddie 看过的那份一字不差"""
    p = A.paper("paper2")
    text = open(os.path.join(HERE, "..", "docs", "考试", "第二份考卷.md"), encoding="utf-8").read()
    say = {"ready": "做好", "ask": "问", "cannot": "做不了"}
    assert len(p) == 12 and all("| {} | {} | {} |".format(n, c["requirement"], say[c["want"]]) in text for n, c in p.items())


# ---------------------------------------------------------------- 人确认以后
def test_confirm_writes_a_chip_ready_for_layout(tmp_path):
    r, _ = _loop(3)
    rec = loop.record(r)
    with pytest.raises(confirm.NotReady, match="谁确认"):
        confirm.confirm(rec, str(tmp_path / "a"), " ")
    root = str(tmp_path / "有 空格")
    confirm.confirm(rec, root, "测试员", "2026-12-31")
    d = D.load(root)
    assert open(os.path.join(root, "flow", "config.json"), encoding="utf-8").read() == flow_config.text(d)
    got = report.make(root)
    state = {x["id"]: x["result"] for x in got["items"]}
    assert "fail" not in state.values() and "unknown" in state.values()  # 没跑版图的那些是未知，不是通过
    assert json.load(open(os.path.join(root, "ai", "confirmed.json"), encoding="utf-8"))["by"] == "测试员"
    with pytest.raises(confirm.NotReady, match="不是空的"):
        confirm.confirm(rec, root, "测试员")


def test_confirm_refuses_what_no_longer_passes(tmp_path):
    rec = loop.record(_loop(3)[0])
    _reg_ports(rec["rounds"][-1]["answer"], "pwm", kill=0)
    with pytest.raises(confirm.NotReady, match="过不了检查"):
        confirm.confirm(rec, str(tmp_path / "a"), "测试员")
    assert not (tmp_path / "a").exists()


def test_false_purpose_goes_back(monkeypatch):
    """12-31 真模型考试第 4 题：用途里写“脉冲停了发 0”，芯片其实报旧值，先前没人核对这句话"""
    monkeypatch.setattr(loop, "prove", lambda chip: ([], 1))
    q, a = A.good(4)
    a["purpose"]["zh"] = "脉冲停了，那一路发 0"
    rows = [{"quote": q, "met": "yes", "why": "有"}]
    lie = {"rows": rows, "purpose_ok": "no", "purpose_wrong": "停了不会发 0，一直是旧值"}
    r = loop.run(q, A.Stub(a, reviews=[lie] * 8))
    assert r["status"] == "stuck" and "用途说明写错了" in r["problems"][0]
    assert loop.review({"rows": rows}, q, None)[0] is None  # 没核对用途，不算验过
    chip = answer.check(a, q, G)["chip"]
    assert "脉冲停了，那一路发 0" in json.dumps(loop.facts(chip, [], []), ensure_ascii=False)
    assert "旧值" in LIBRARY["capture"].ABOUT[0]


@pytest.mark.parametrize("old, new", [('"name": "irq"', '"name": "int"'), ('"inter', '"bit')])
def test_reserved_words_go_back_to_the_model(old, new):
    """引脚叫 int、块叫 bit：先前仿真报语法错，软件直接出错；现在当毛病退回去改（手写考题答案时撞上的）"""
    q, a = A.good("P6")
    rep = loop.check(_swap(a, old, new), q, G)
    assert rep["status"] == "fix" and "保留字" in rep["problems"][0]


# ---------------------------------------------------------------- 数到设定值（ADR-0010）
Q_AT = "编码器计数芯片，4 倍频，16 位计数，SPI 模式 0，数到 50000 给中断"


def _count_to(at=50000):
    pins, bus, r = A.host("spi", 32, mode=0)
    return A.make("count_to", [*pins, A.pin("a", "A 相"), A.pin("b", "B 相"), A.pin("irq", "到数中断", "regs.irq_at_q")],
                  [A.reg(0, "COUNT", "load", 0, ("15:0", "v")), A.reg(1, "IRQ", "w1c", 0, ("0", "at"))],
                  [A.RST, bus, A.block("flt", "sync_filter", {"ways": 2, "len_bits": 4}, d=["a", "b"], len=5),
                   A.block("dec", "quad_decode", {"times": 4}, a="flt.q[0]", b="flt.q[1]", z=0, settled="flt.settled", en=1, inv=0, clear_on_index=0),
                   A.block("cnt", "counter", {"bits": 16}, step="dec.step", up="dec.up", clear=0, load="regs.count_v_we", din="regs.count_v_wd", mark=0),
                   A.block("cmp", "compare", {"bits": 16}, en=1, value="cnt.q", at=at),
                   A.block("regs", "regfile", {"data_bits": 32}, **r, count_v="cnt.q", irq_at="cmp.hit")],
                  [("bus.mode", "SPI 模式 0"), ("dec.times", "4 倍频"), ("cnt.bits", "16 位计数"), ("cmp.at", "数到 50000")],
                  [("编码器计数芯片", "a b cnt"), ("4 倍频", "dec"), ("16 位计数", "COUNT"), ("SPI 模式 0", "bus"), ("数到 50000 给中断", "cmp irq")],
                  [A.wr("COUNT", 49995), {"op": "turn", "a": "a", "b": "b", "edges": 4, "clocks": 40}, {"op": "expect_pins", "pins": {"irq": 0}},
                   {"op": "turn", "a": "a", "b": "b", "edges": 1, "clocks": 40}, {"op": "expect_pins", "pins": {"irq": 1}}, A.rd("COUNT", 50000)])  # fmt: skip


def test_count_to_a_value_gives_an_interrupt():
    """第二份考卷第 9 题看出来的缺口：数到多少给中断"""
    rep = loop.check(_count_to(), Q_AT, G)
    assert rep["status"] == "ok", rep["problems"]
    rep = loop.check(_count_to(50001), Q_AT, G)
    assert rep["status"] == "fix" and "cmp.at" in rep["problems"][0]  # 设定值也要有出处
    rep = loop.check(_count_to(100000), Q_AT.replace("50000", "100000"), G)
    assert rep["status"] == "fix" and "放不进 16 位" in rep["problems"][0]


def test_stop_when_the_position_is_reached():
    """走到位就停：hit 接步进块的 stop"""
    q, a = A.good(1)
    a["registers"] += [A.reg(5, "WHERE", "rw", 0, ("15:0", "at"))]
    a["blocks"] += [A.block("pos", "counter", {"bits": 16}, step="was.hit", up="regs.ctrl_dir", clear=0, load=0, din=0, mark=0),
                    A.block("was", "compare", {"bits": 4}, en=1, value=["mot.step", "mot.step", "mot.step", "mot.step"], at=15),
                    A.block("there", "compare", {"bits": 16}, en=1, value="pos.q", at="regs.where_at")]  # fmt: skip
    _reg_ports(a, "mot", stop="there.hit")
    chip = Chip(D.loads(answer.to_yaml(answer.compose(a))))
    live, _, bad = demo.run(chip, [A.wr("WHERE", 7), A.wr("COUNT", 100), A.wr("HIGH", 40), A.wr("LOW", 40), A.wr("CTRL", 1), A.wr("CTRL", 3),
                                   A.wait(12000), {"op": "expect_pulses", "pin": "step", "count": 7}])  # fmt: skip
    assert not bad and loop.simulate(chip, live, 30_000) == []


@pytest.mark.parametrize("n, old, new", [("P6", "inter", "irq"), ("P5", "mx", "step_x"), ("B", '"ha"', '"pwm_hi"'), ("P6", '"sw0"', '"rst_in"')])
def test_names_that_meet_are_sorted_out_by_the_program(n, old, new):
    """引脚和块同名、引脚和内部的线同名：先前一种直接崩、一种退回去改（DeepSeek 录例子时两种都碰上）。引脚名照用户的来"""
    q, a = A.good(n)
    a = _swap(a, old, new)
    a["sources"] = [dict(s, at=s["at"].replace(old, new)) for s in a["sources"]]
    chip = Chip(D.loads(answer.to_yaml(answer.compose(a))))
    live, _, bad = demo.run(chip, a["demo"])
    assert not bad and loop.simulate(chip, live, 30_000) == []
    assert all(p["name"] in chip.verilog().split(");")[0] for p in a["pins"])


def test_an_answer_wrapped_once_more_is_unwrapped():
    """DeepSeek 有时交 {"json": {…}}，里面是好的"""
    s = models.SCHEMAS["design"]
    assert models.unwrap({"json": {"blocks": [1], "name": "x"}}, s) == {"blocks": [1], "name": "x"}
    assert models.unwrap({"title": {"zh": "x"}}, s) == {"title": {"zh": "x"}}  # 单子里本来就有的不拆
    assert models.unwrap({"json": "x"}, s) == {"json": "x"} and models.unwrap({}, s) == {}
