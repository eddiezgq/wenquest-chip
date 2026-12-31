# -*- coding: utf-8 -*-
"""指纹、流程设置、报告命令"""

import ast
import json
import os
import shutil

import pytest

from wqchip import estimate, flow_config, inputs, report, tools
from wqchip.schema import design as D

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHIP = os.path.join(REPO, "designs", "wq-encif")


@pytest.fixture
def chip(tmp_path):
    root = tmp_path / "有 空格"
    shutil.copytree(CHIP, root)
    return str(root)


def test_flow_settings_come_from_the_design():
    with open(os.path.join(CHIP, "flow", "config.json"), encoding="utf-8") as f:
        assert f.read() == flow_config.text(D.load(CHIP)), "改了 design.yaml 要跑 python -m wqchip.flow_config"


def test_flow_cannot_override_a_limit():
    d = D.load(CHIP)
    d["implementation"]["flow"]["MAX_TRANSITION_CONSTRAINT"] = 1.5
    with pytest.raises(D.DesignError, match="MAX_TRANSITION"):
        flow_config.config(d)


def _record(root):
    d = D.load(root)
    rec = {k: inputs.now(root, d, k) for k in ("sim", "gate_sim", "layout")}
    with open(os.path.join(root, inputs.RECORD), "w", encoding="utf-8") as f:
        json.dump(rec, f)


def _by_id(root):
    return {i["id"]: i["result"] for i in report.make(root)["items"]}


@pytest.mark.parametrize("rel", ["rtl/wq_encif.v", "flow/config.json"])
def test_one_changed_letter_makes_the_layout_stale(chip, rel):
    """细则验收：改一个字不重跑版图，版图项全变未知"""
    _record(chip)
    assert _by_id(chip)["R1"] == "pass"
    with open(os.path.join(chip, rel), "a", encoding="utf-8") as f:
        f.write(" ")
    got = _by_id(chip)
    assert {got[k] for k in got if k[0] in "TPR" or k == "S3"} == {"unknown"}
    assert got["S1"] == ("unknown" if rel.startswith("rtl") else "pass")


def test_line_endings_do_not_matter(chip):
    _record(chip)
    p = os.path.join(chip, "rtl", "wq_encif.v")
    with open(p, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with open(p, "wb") as f:
        f.write(data.replace(b"\n", b"\r\n"))
    assert _by_id(chip)["R1"] == "pass"


def test_broken_report_file_is_unknown_not_a_crash(chip):
    _record(chip)
    with open(os.path.join(chip, "out", "layout", "metrics.json"), "w", encoding="utf-8") as f:
        f.write("{")
    assert _by_id(chip)["T1"] == "unknown"


def test_unknown_process_is_said(chip):
    d = D.load(chip)
    with pytest.raises(D.DesignError, match="gf180"):
        report.process("gf180")
    assert report.process(d["implementation"]["process"])["max_transition_ns"] == 0.75


def test_command(chip, monkeypatch, capsys, tmp_path):
    out = tmp_path / "r.json"
    monkeypatch.setattr("sys.argv", ["report", chip, "--lang", "en", "--json", str(out)])
    code = report.main()
    r = json.loads(out.read_text(encoding="utf-8"))
    assert code == {"pass": 0, "fail": 1, "unknown": 2}[r["result"]]
    assert r["verdict"]["en"] in capsys.readouterr().out


def test_checks_are_pure():
    """判定不许碰文件、网络、别的程序"""
    folder = os.path.join(REPO, "wqchip", "checks")
    for name in os.listdir(folder):
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            used = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            used |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            assert used <= {"math"}, name
            assert not any(isinstance(n, ast.Name) and n.id in ("open", "exec", "eval") for n in ast.walk(tree))


def test_short_table_for_the_web_is_strict_too(monkeypatch):
    """原来缺天线、KLayout 数据也算过，翻转和扇出超限没看（X1 修）"""
    monkeypatch.syspath_prepend(os.path.join(REPO, "layout"))
    import collect

    zero = ("magic_drc_errors", "klayout_drc_errors", "lvs_errors", "antenna_violations", "max_slew_violations",
            "max_cap_violations", "max_fanout_violations")  # fmt: skip
    ok = dict({k: 0 for k in zero}, setup_ws_ns=1.0, hold_ws_ns=0.1)
    assert all(collect.clean(ok).values())
    for k in ok:
        assert not all(collect.clean({a: b for a, b in ok.items() if a != k}).values()), k
        assert not all(collect.clean(dict(ok, **{k: -1})).values()), k


@pytest.mark.parametrize("name", ["wq-encif", "wq-pwm3", "wq-sens"])
def test_sample_chips_as_committed(name):
    """三颗样板芯片 19 项全过。代码、设置、版图任何一样单独改了，这里先红"""
    got = report.make(os.path.join(REPO, "designs", name))
    assert [i["id"] for i in got["items"] if i["result"] != "pass"] == [] and len(got["items"]) == 19
    assert got["verdict"]["zh"] == "能流片（按开源工具的检查）"


@pytest.mark.skipif(not tools.have("yosys"), reason="没装 Yosys")
@pytest.mark.parametrize("name", ["wq-encif", "wq-pwm3", "wq-sens"])
def test_area_estimate_is_near_the_layout(name):
    """细则验收：面积估算和真版图差不超过 25%"""
    root = os.path.join(REPO, "designs", name)
    d = D.load(root)
    with open(os.path.join(root, d["code"]["files"][0]), encoding="utf-8") as f:
        guess = estimate.run([f.read()], d["code"]["top"])["area_um2"]
    with open(os.path.join(root, "out", "layout", "metrics.json"), encoding="utf-8") as f:
        real = json.load(f)["design__instance__area__stdcell"]
    assert abs(guess / real - 1) < 0.25

def test_fresh_answers_for_the_layout_job(chip, monkeypatch, capsys):
    def ask():
        monkeypatch.setattr("sys.argv", ["inputs", chip, "layout", "--fresh"])
        inputs.main()
        return capsys.readouterr().out.strip()

    _record(chip)
    assert ask() == "1"
    with open(os.path.join(chip, "flow", "config.json"), "a", encoding="utf-8") as f:
        f.write(" ")
    assert ask() == "0"
