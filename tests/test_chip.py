# -*- coding: utf-8 -*-
"""整颗芯片：连线有错说得出哪一块哪个口；生成的代码、参考模型、手写的那份三方一致"""

import copy
import os
import sys

import pytest

from wqchip import cosim, equiv, tools, verify
from wqchip.chip import Chip
from wqchip.schema import design as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHIP = os.path.join(REPO, "designs", "wq-encif")
DESIGN = D.load(CHIP)
sys.path.insert(0, os.path.join(CHIP, "model"))
import encif as E  # noqa: E402

NAMES = ["enc_a", "enc_b", "enc_z", "sclk", "cs_n", "mosi", "rst_n"]
prove = pytest.mark.skipif(not all(tools.have(t) for t in ("yosys", "smtbmc", "z3")), reason="没装 Yosys 或 Z3")


def designs():
    root = os.path.join(REPO, "designs")
    return [os.path.join(root, n) for n in sorted(os.listdir(root)) if os.path.exists(os.path.join(root, n, "design.yaml"))]


@pytest.mark.parametrize("root", designs(), ids=os.path.basename)
def test_code_in_the_repo_is_the_generated_one(root):
    """生成的代码不许手改"""
    d = D.load(root)
    with open(os.path.join(root, d["code"]["files"][0]), encoding="utf-8") as f:
        assert f.read() == Chip(d).verilog() == Chip(D.load(root)).verilog()


@pytest.mark.skipif(not tools.have("iverilog"), reason="没装 Icarus Verilog")
def test_blocks_model_and_handwritten_agree():
    c = Chip(DESIGN)
    code = c.verilog()
    total = 0
    for name, st in E.cases().items():
        words = [{k: x >> i & 1 for i, k in enumerate(NAMES)} for x in st.w]
        want = c.run(words)
        assert cosim.differences(cosim.run(code, "wq_encif", [(k, 1) for k in NAMES], [("miso", 1)], words), want) == [], name
        after = [0] + [x[3] for x in E.run(st.w)][:-1]  # 手写的参考模型在时钟沿之后采样，差一拍
        assert all(a["miso"] == b for a, b, w in zip(want, after, words, strict=True) if w["rst_n"]), name
        total += len(words)
    assert total > 25000


@prove
def test_blocks_prove_equal_to_handwritten():
    """细则验收：不只仿真一致，还证明功能相同；改坏一处就证不过"""
    ref = DESIGN["code"]["reference"]
    with open(os.path.join(CHIP, ref["file"]), encoding="utf-8") as f:
        old = f.read()
    code = Chip(DESIGN).verilog()
    r = equiv.prove(old, code, "wq_encif", ref["rename"])
    assert r == {"result": "pass", "points": 154, "unproven": []}  # 153 个触发器和 1 个输出
    bad = code.replace("ctrl_flen_r <= 4'h3;", "ctrl_flen_r <= 4'h2;")
    assert bad != code and equiv.prove(old, bad, "wq_encif", ref["rename"])["result"] == "unknown"


@prove
def test_whole_chip_is_proven_with_its_own_params():
    r = verify.chip(CHIP)
    assert r["result"] == "pass" and len(r["properties"]) > 40
    assert all(p["what"]["zh"] and p["what"]["en"] for p in r["properties"])


def broken(change):
    d = copy.deepcopy(DESIGN)
    b = {x["id"]: x for x in d["blocks"]}
    pins = {p["name"]: p for p in d["spec"]["pins"]}
    change(d, b, pins)
    with pytest.raises(D.DesignError) as e:
        Chip(d).verilog()
    return e.value.problems


@pytest.mark.parametrize(
    "change, says",
    [
        (lambda d, b, p: b["quad"]["ports"].pop("en"), ["quad", "en", "悬空"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="flt.q"), ["quad", " a", "1 位", "3 位"]),
        (lambda d, b, p: b["flt"]["ports"].update(d=["enc_a", "enc_b"]), ["flt", "3 位", "2 位"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="flt.q[3]"), ["quad", "只有 3 位"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="flt.qq"), ["quad", "没有 qq", "settled"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="nobody"), ["quad", "没有 nobody"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="miso"), ["quad", "没有 miso 这个输入引脚"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="clk"), ["quad", "时钟"]),
        (lambda d, b, p: b["quad"]["ports"].update(a=2), ["quad", "放不进"]),
        (lambda d, b, p: b["quad"]["ports"].update(step="flt.q[0]"), ["quad", "step", "是输出"]),
        (lambda d, b, p: b["quad"]["ports"].update(foo="flt.q[0]"), ["quad", "foo", "没有这个输入"]),
        (lambda d, b, p: b["flt"].update(type="magic"), ["flt", "magic", "sync_filter"]),
        (lambda d, b, p: b["flt"]["params"].update(ways=9), ["flt", "ways", "1–8"]),
        (lambda d, b, p: b["flt"]["params"].update(way=3), ["flt", "没有 way"]),
        (lambda d, b, p: p["miso"].pop("from"), ["miso", "from"]),
        (lambda d, b, p: p["miso"].update({"from": "cnt.q"}), ["miso", "1 位", "32 位"]),
        (lambda d, b, p: b["flt"]["ports"].update(d=["enc_a", "enc_b", 0]), ["enc_z", "没有接到"]),
        (lambda d, b, p: d["blocks"].append(dict(b["regs"], id="r2")), ["r2", "只能有一个"]),
        (lambda d, b, p: b["quad"]["ports"].update(a="quad.step"), ["绕成了圈", "quad.step"]),
        (lambda d, b, p: d["spec"]["registers"][1]["fields"][0].pop("name"), ["regs", "CTRL", "name"]),
        (lambda d, b, p: d["spec"]["registers"][2].update(name="CTRL"), ["regs"]),
        (lambda d, b, p: p["enc_a"].update(name="flt_q"), ["flt_q"]),
    ],
)
def test_wiring_mistakes_name_the_block_and_port(change, says):
    text = "\n".join(broken(change))
    for s in says:
        assert s in text, text


def test_all_wiring_mistakes_at_once():
    def two(d, b, p):
        b["quad"]["ports"].pop("en")
        b["cnt"]["ports"].pop("mark")

    assert len(broken(two)) == 2


def test_swapped_wires_are_seen_by_the_model():
    """连得上但连反了：不算连线错，要靠仿真看出来"""
    d = copy.deepcopy(DESIGN)
    d["blocks"][0]["ports"]["d"] = ["enc_b", "enc_a", "enc_z"]
    st = E.cases()["溢出"]
    words = [{k: x >> i & 1 for i, k in enumerate(NAMES)} for x in st.w]
    a, b = Chip(DESIGN).run(words, ["cnt.q"]), Chip(d).run(words, ["cnt.q"])
    assert a[-1]["cnt.q"] != b[-1]["cnt.q"]
