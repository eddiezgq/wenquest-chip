# -*- coding: utf-8 -*-
"""功能块库：入库检查的记录是现在这份代码的；每块的代码和参考模型逐拍一致；参数超范围当场拒绝"""

import json
import re

import pytest
import yaml

from wqchip import cosim, equiv, estimate, formal, qualify, tools
from wqchip.blocks import LIBRARY, ParamError

sim = pytest.mark.skipif(not tools.have("iverilog"), reason="没装 Icarus Verilog")
prove = pytest.mark.skipif(not all(tools.have(t) for t in ("yosys", "smtbmc", "z3")), reason="没装 Yosys 或 Z3")
with open(qualify.RECORD, encoding="utf-8") as _f:
    RECORD = json.load(_f)
EACH = pytest.mark.parametrize("name", sorted(LIBRARY))


@EACH
def test_qualified_as_it_is_now(name):
    """块的代码改过就要重新做入库检查：python -m wqchip.qualify 块名"""
    r = RECORD[name]
    assert r["fingerprint"] == qualify.fingerprint(LIBRARY[name])
    assert r["result"] == "pass" and len(r["sets"]) == 3
    assert r["mutation"]["total"] >= 20 and not r["mutation"]["missed"]
    assert all(x["why"] for x in r["mutation"]["excused"])


def test_record_has_nothing_else():
    assert list(RECORD) == list(LIBRARY)


@sim
@EACH
def test_code_matches_model(name):
    for p in LIBRARY[name].SETS:
        b = LIBRARY[name](p)
        assert cosim.block(b, b.random_run(7, 1500)) == []


@prove
@EACH
def test_smallest_set_is_proven(name):
    b = LIBRARY[name](LIBRARY[name].SETS[0])
    rows = formal.prove(b.verilog("m"), "m", b.DEPTH, b.COVER, 900)
    assert [r for r in rows if r["result"] != "pass"] == []


@EACH
def test_every_block_is_complete(name):
    """五样齐；端口、性质都有中英文；代码里没有只在自己电脑上才认的写法"""
    c = LIBRARY[name]
    b = c()
    assert c.TYPE == name and c.GROUP in ("comm", "encoder", "motor", "common") and all(c.TITLE) and all(c.ABOUT)
    asserts, covers = formal.names(b.verilog("m"))
    assert set(asserts + covers) == set(b.PROPS) and asserts
    for zh, en in list(b.PROPS.values()) + [c.TITLE, c.ABOUT] + [(d.zh, d.en) for d in c.PARAMS.values()]:
        assert zh and en and not re.search("[\u4e00-\u9fff]", en)
    assert b.verilog("m") == c().verilog("m")
    plain = re.sub(r"//[^\n]*", "", b.verilog("m"))
    assert not re.search("[\u4e00-\u9fff]", plain) and "initial" not in plain.split("`ifdef FORMAL")[0]


@EACH
def test_params_out_of_range_are_refused(name):
    for k, d in LIBRARY[name].PARAMS.items():
        for bad in (["x"], "x", None, True, -1) + (() if d.choices else (d.lo - 1, d.hi + 1)):
            with pytest.raises(ParamError, match=k):
                LIBRARY[name]({k: bad})
    with pytest.raises(ParamError, match="没有 nope"):
        LIBRARY[name]({"nope": 1})


@prove
def test_equivalence_sees_a_difference():
    a = LIBRARY["counter"]({"bits": 8}).verilog("m")
    assert equiv.prove(a, a, "m")["result"] == "pass"
    b = a.replace("if (mark) mark_r <= q_r;", "if (mark) mark_r <= din;")
    r = equiv.prove(a, b, "m")
    assert b != a and r["result"] == "unknown" and any("mark" in x for x in r["unproven"])


@prove
def test_estimate_grows_with_the_width():
    a, b = (estimate.run([LIBRARY["counter"]({"bits": n}).verilog("m")], "m") for n in (8, 32))
    assert 2 < b["area_um2"] / a["area_um2"] < 6 and a["max_mhz"] > 50


@EACH
def test_names_survive_yaml(name):
    """YAML 会把 off、on、no、y 读成真假：端口、参数不许叫这种名字（2026-12-30 PWM 的 off 端口就这样连不上过）"""
    b = LIBRARY[name]()
    for n in [p.name for p in b.ports()] + list(b.PARAMS):
        assert yaml.safe_load(n) == n
