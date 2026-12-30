# -*- coding: utf-8 -*-
"""签核判定的标准测试集（tests/golden/）：该拦的被该拦的那一项拦，缺数据判未知，好的不误报"""

import copy
import json
import os

import pytest
import yaml

from wqchip import report
from wqchip.checks import signoff as S
from wqchip.schema import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGN = D.load(os.path.join(os.path.dirname(HERE), "designs", "wq-encif"))
PROCESS = report.process("sky130A")
with open(os.path.join(HERE, "golden", "metrics-2026-12-30.json"), encoding="utf-8") as _f:
    REAL = json.load(_f)
with open(os.path.join(HERE, "golden", "cases.yaml"), encoding="utf-8") as _f:
    CASES = yaml.safe_load(_f)
KINDS = ("sim", "gate_sim", "formal", "layout")


def good(real=False):
    """测试用的“全好”数据：真报告把超限的计数清零，再配上测试用的仿真、形式验证、密度结果"""
    m = {k: 0 if not real and ("max_slew" in k or "max_fanout" in k) else v for k, v in REAL.items()}
    mark = {k: {"x.v": "指纹"} for k in KINDS}
    return {
        "metrics": m,
        "sim": {"cases": [{"name": "甲", "match": True}]},
        "gate_sim": {"cases": [{"name": "甲", "mismatches": 0}]},
        "formal": {"properties": [{"name": "p1", "result": "pass"}]},
        "density": {"clear_area": {"li1": 0.7, "m1": 0.7, "m2": 0.7, "m3": 0.7, "m4": 0.7, "m5": 1.0}},
        "recorded": mark,
        "now": copy.deepcopy(mark),
    }


def judged(case):
    r, d = good(case.get("base") == "real"), copy.deepcopy(DESIGN)
    d["implementation"]["limits"]["max_transition_ns"]["value"] = 0.75
    for k, v in case.get("metrics", {}).items():
        assert k in r["metrics"], "报告里没有这个名字，例子写错了：" + k
        if v is None:
            del r["metrics"][k]
        else:
            r["metrics"][k] = v
    r.update(case.get("replace", {}))
    for k in case.get("stale", []):
        r["now"][k] = {"x.v": "改过了"}
    for k, v in case.get("design", {}).items():
        d["implementation"]["limits"][k]["value"] = v
    if "waive" in case:
        d["implementation"]["waivers"] = [{"item": "T6", "nets": case["waive"], "reason": "测试", "by": "测试"}]
    return S.judge(d, PROCESS, r)


@pytest.mark.parametrize("group, case", [pytest.param(g, c, id=c["id"]) for g, cs in CASES.items() for c in cs])
def test_golden(group, case):
    got = judged(case)
    assert {i["id"]: i["result"] for i in got["items"] if i["result"] != "pass"} == case["expect"]
    assert got["result"] == {"wrong": "fail", "unknown": "unknown", "right": "pass"}[group]


def test_ids_are_unique_and_every_item_is_covered():
    ids = [c["id"] for cs in CASES.values() for c in cs]
    assert len(ids) == len(set(ids))
    hit = {k for g in ("wrong", "unknown") for c in CASES[g] for k in c["expect"]}
    assert hit == set(S.NAMES) == {i["id"] for i in judged({})["items"]}


def test_removing_any_number_never_leaves_a_pass():
    """细则验收：删掉任何一个要用的数，都变未知"""
    base = good()
    used = 0
    for k in list(base["metrics"]):
        m = dict(base["metrics"])
        del m[k]
        got = S.judge(DESIGN, PROCESS, dict(base, metrics=m))
        off = [i["result"] for i in got["items"] if i["result"] != "pass"]
        if off:
            used += 1
            assert set(off) == {"unknown"} and got["result"] == "unknown", k
    assert used == 9 * 5 + 18  # 五项各看九个工况，另外 18 个数


@pytest.mark.parametrize("what", ["metrics", "sim", "gate_sim", "formal", "density", "recorded", "now"])
@pytest.mark.parametrize("junk", [None, {}, [], "x", 0, {"cases": ["x"], "properties": [1], "clear_area": 3, "sim": 1}])
def test_junk_reports_are_unknown(what, junk):
    got = S.judge(DESIGN, PROCESS, dict(good(), **{what: junk}))
    assert got["result"] == "unknown"


def test_a_violation_wins_over_missing_corners():
    case = {"metrics": {"timing__hold__ws__corner:min_ff_n40C_1v95": -1.0, "timing__hold__ws__corner:nom_tt_025C_1v80": None}}
    assert judged(dict(case))["result"] == "fail"


def test_same_words_in_two_languages():
    for i in judged({"base": "real"})["items"]:
        for part in (i["name"], i["why"]):
            assert part["zh"] and part["en"] and not any("\u4e00" <= c <= "\u9fff" for c in part["en"])
