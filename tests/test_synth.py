# -*- coding: utf-8 -*-
import json
import os

import pytest

from wqchip import synth, tools

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "designs", "wq-encif")
yosys = pytest.mark.skipif(not tools.have("yosys"), reason="没装 Yosys")


@yosys
def test_flipflops_match_the_layout():
    """两套工具各数各的：本机综合出的触发器，和版图里的一样多；没有意外的锁存器"""
    got = synth.run([os.path.join(ROOT, "rtl", "wq_encif.v")], "wq_encif")
    with open(os.path.join(ROOT, "out", "layout", "result.json"), encoding="utf-8") as f:
        assert got["flipflops"] == json.load(f)["flipflops"] == 153
    assert got["latches"] == 0 and got["cells"] > got["flipflops"]


@yosys
def test_a_latch_is_counted(tmp_path):
    p = tmp_path / "有 空格.v"
    p.write_text("module m(input e, input d, output reg q); always @* if (e) q = d; endmodule", encoding="utf-8")
    assert synth.run([str(p)], "m")["latches"] == 1


@yosys
def test_bad_code_is_an_error(tmp_path):
    p = tmp_path / "bad.v"
    p.write_text("module m(input a; endmodule", encoding="utf-8")
    with pytest.raises(RuntimeError, match="综合没成"):
        synth.run([str(p)], "m")


def test_top_name_cannot_carry_commands():
    with pytest.raises(ValueError):
        synth.run([], "m; exec -- ls")


def test_missing_tool_is_said(monkeypatch):
    monkeypatch.setattr(tools.shutil, "which", lambda _, path=None: None)
    with pytest.raises(tools.Missing, match="没找到"):
        tools.find("yosys")


@pytest.mark.skipif(not os.environ.get("GITHUB_ACTIONS"), reason="只在检查服务器上要求工具装全")
@pytest.mark.parametrize("name", sorted(tools.NAMES))
def test_ci_has_every_tool(name):
    """少一件工具，相关测试就会悄悄跳过，绿灯是假的（2026-12-30 Windows 上形式验证就这样漏跑过一次）"""
    assert tools.find(name)


def test_tools_that_pip_puts_aside_are_found(tmp_path, monkeypatch):
    """Windows 上 z3.exe 在 Python 的 bin 目录，不在搜索路径里"""
    exe = tmp_path / "bin" / ("z3.exe" if os.name == "nt" else "z3")
    exe.parent.mkdir()
    exe.write_bytes(b"")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(tools.sys, "prefix", str(tmp_path))
    assert os.path.samefile(tools.find("z3"), exe)
    assert str(exe.parent) in tools.env()["PATH"]
