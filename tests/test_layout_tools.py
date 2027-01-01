# -*- coding: utf-8 -*-
"""版图流程里自己补的那一步：弱单元换大一号，只换号，不动逻辑"""

import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "layout"))
import retry  # noqa: E402
import upsize  # noqa: E402

HAVE = {"nor2": (1, 2, 4, 8), "nor3": (1, 2, 4), "a222oi": (1,), "and2": (0, 1, 2, 4), "dfrtp": (1, 2, 4), "buf": (1, 2, 4), "o21ai": (0, 1, 2, 4)}
LIB = "\n".join("module sky130_fd_sc_hd__{}_{} (a);".format(b, n) for b, ns in HAVE.items() for n in ns)


def gate(base, name, out, *ins):
    pins = ["    .{}({})".format(p, n) for p, n in zip("ABCDEFG", ins, strict=False)]
    return "  sky130_fd_sc_hd__{} {} (\n{},\n    .{}({})\n  );\n".format(base, name, ",\n".join(pins), "Y" if base != "dfrtp_1" else "Q", out)


def chip(first, loads):
    return "module t;\n" + first + "".join(gate("buf_1", "_{}_".format(k), "o{}".format(k), "n") for k in range(loads)) + "endmodule\n"


def kind(text):
    return re.search(r"sky130_fd_sc_hd__(\w+) (?:_x_|\\\S+ )", text).group(1)


def test_weak_gates_grow_with_the_load():
    for base, loads, want in (("nor2_1", 1, "nor2_1"), ("nor3_1", 1, "nor3_2"), ("nor3_1", 2, "nor3_4"),
                              ("nor2_1", 2, "nor2_2"), ("nor2_1", 3, "nor2_4"), ("nor2_1", 4, "nor2_4"),
                              ("nor2_8", 2, "nor2_8"), ("o21ai_0", 1, "o21ai_1"), ("and2_0", 5, "and2_1"), ("and2_0", 6, "and2_2"),
                              ("dfrtp_1", 5, "dfrtp_1"), ("dfrtp_1", 11, "dfrtp_4"), ("a222oi_1", 9, "a222oi_1")):  # fmt: skip
        new, _ = upsize.upsize(chip(gate(base, "_x_", "n", "a", "b"), loads), LIB)
        assert kind(new) == want, (base, loads)


def test_only_the_size_changes():
    old = chip(gate("nor2_1", "\\u.x[3] ", "n", "\\u.q [2]", "b"), 2)
    new, done = upsize.upsize(old, LIB)
    assert new != old and new.replace("nor2_2", "nor2_1") == old
    assert sum(done.values()) == 1 and "buf_2" not in new


def test_odd_names_count_as_loads():
    text = "module t;\n" + gate("nor2_1", "_x_", "\\u.n [4]", "a", "b")
    text += gate("buf_1", "_1_", "p", "\\u.n [4]") + gate("buf_1", "_2_", "q", "\\u.n [4]")
    assert kind(upsize.upsize(text, LIB)[0]) == "nor2_2"


# ---------------------------------------------------------------- 没收干净，对症再跑（ADR-0009）
REPORT = """max slew

Pin                                        Limit        Slew       Slack
------------------------------------------------------------------------
_0967_/A3                               0.750000    1.013444   -0.263444 (VIOLATED)
_0966_/Y                                0.750000    1.013443   -0.263443 (VIOLATED)
b.x[3]/X                                0.750000    0.800000   -0.050000 (VIOLATED)

max fanout

_0001_/Y                                10   12   -2 (VIOLATED)
"""
NET = "sky130_fd_sc_hd__nor4_1 _0966_ (.A(a),.Y(n));\nsky130_fd_sc_hd__a311oi_2 _0967_ (.A3(n));\nsky130_fd_sc_hd__buf_2 \\b.x[3]  (.A(q),.X(z));"
BASE = {"DESIGN_REPAIR_MAX_SLEW_PCT": 40, "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 40, "EXTRA_EXCLUDED_CELLS": ["sky130_fd_sc_hd__buf_1"]}


def test_who_drives_the_slow_nets():
    assert retry.drivers(NET, [REPORT, REPORT, "max cap\n"]) == {"nor4_1": 1, "buf_2": 1}


def test_what_changes_next():
    c, why = retry.following(BASE, False, {"nor4_1": 1, "buf_2": 1})
    assert c["EXTRA_EXCLUDED_CELLS"] == ["sky130_fd_sc_hd__buf_1", "sky130_fd_sc_hd__nor4_1"] and "nor4_1" in why
    assert c["DESIGN_REPAIR_MAX_SLEW_PCT"] == 40
    c, _ = retry.following(BASE, False, {"buf_2": 1})  # 缓冲器不归大小号管：加余量
    assert c["DESIGN_REPAIR_MAX_SLEW_PCT"] == c["GRT_DESIGN_REPAIR_MAX_SLEW_PCT"] == 45 and retry.following(c, False, {"buf_2": 1})[0] is None
    a, _ = retry.following(BASE, True, {})
    b, _ = retry.following(a, True, {})
    assert (a["DESIGN_REPAIR_MAX_SLEW_PCT"], b["DESIGN_REPAIR_MAX_SLEW_PCT"]) == (30, 20) and retry.following(b, True, {})[0] is None
    assert BASE["EXTRA_EXCLUDED_CELLS"] == ["sky130_fd_sc_hd__buf_1"]


def _try(tmp_path, n, net, report, gds=True):
    run = tmp_path / "run"
    shutil.rmtree(run, ignore_errors=True)
    (run / "50-openroad-stapostpnr" / "ss").mkdir(parents=True)
    (run / "50-openroad-stapostpnr" / "ss" / "checks.rpt").write_text(report)
    if net:
        (run / "final" / "nl").mkdir(parents=True)
        (run / "final" / "nl" / "a.nl.v").write_text(net)
        (run / "final" / "gds").mkdir()
        if gds:
            (run / "final" / "gds" / "a.gds").write_text("x")
    return subprocess.run([sys.executable, retry.__file__, str(n), str(tmp_path / "c.json"), str(run), str(tmp_path / "log.json")]).returncode


def test_tries_are_limited_and_written_down(tmp_path):
    (tmp_path / "c.json").write_text(json.dumps(BASE))
    assert _try(tmp_path, 1, NET, REPORT) == 10
    assert _try(tmp_path, 2, None, "") == 10  # 崩了
    assert _try(tmp_path, 3, NET, "max slew\n") == 0
    assert _try(tmp_path, 4, NET, REPORT) == 11  # 第四次还不干净：到此为止，照实判
    log = json.loads((tmp_path / "log.json").read_text(encoding="utf-8"))
    assert [x["finished"] for x in log] == [True, False, True, True] and log[0]["slow"] == {"buf_2": 1, "nor4_1": 1} and "30%" in log[1]["next"]


def test_half_a_netlist_is_not_a_finished_run(tmp_path):
    """工具崩了也会留下网表，没有版图文件：先前当成走完、没超限，就不再重跑了"""
    (tmp_path / "c.json").write_text(json.dumps(BASE))
    assert _try(tmp_path, 1, NET, "max slew\n", gds=False) == 10
    assert json.loads((tmp_path / "c.json").read_text())["DESIGN_REPAIR_MAX_SLEW_PCT"] == 30


def test_banned_sizes_are_skipped_when_growing():
    text = "sky130_fd_sc_hd__nor4_1 _x_ (.A(a),.Y(n));\n" + "sky130_fd_sc_hd__inv_2 _y_ (.A(n),.Y(z));"
    lib = "".join("module sky130_fd_sc_hd__nor4_{} (\n".format(n) for n in (1, 2, 4))
    assert "nor4_2" in upsize.upsize(text, lib)[0]
    assert "nor4_4" in upsize.upsize(text, lib, ["sky130_fd_sc_hd__nor4_2"])[0]
    assert "nor4_1" not in upsize.upsize(text, lib, ["sky130_fd_sc_hd__nor4_*"])[0]
