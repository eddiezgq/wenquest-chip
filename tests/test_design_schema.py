# -*- coding: utf-8 -*-
"""设计描述：好的读得进来，写错的说得出哪一行、错在哪"""

import os
import re

import pytest

from wqchip.schema import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(os.path.dirname(HERE), "designs", "wq-encif")
with open(os.path.join(HERE, "data", "design-0.1.yaml"), encoding="utf-8") as _f:  # 0.1 的样子，专给这里改坏用
    TEXT = _f.read()


def test_sample_loads_and_agrees_with_the_code():
    assert D.loads(TEXT)["format"].endswith("0.1")
    d = D.load(PATH)
    with open(os.path.join(PATH, d["code"]["reference"]["file"]), encoding="utf-8") as f:
        rtl = f.read()
    ports = re.findall(r"^\s+(input|output)\s+wire\s+(\w+)", rtl, re.M)
    ports = [({"input": "in", "output": "out"}[a], b) for a, b in ports]
    assert [(p["dir"], p["name"]) for p in d["spec"]["pins"]] == ports
    want = {r["addr"] for r in d["spec"]["registers"]}
    assert want == {int(x, 16) for x in re.findall(r"7'h(\d\d): rd =", rtl)}


@pytest.mark.parametrize(
    "old, new, says",
    [
        ("format: wqchip.design/0.1", "format: wqchip.design/9", "只认"),
        ("name: wq_encif\n", "name: 编码器\n", "字母"),
        ("period_ns: 20", "period_ns: 10", "50 MHz"),
        ("clock: {port: clk", "clock: {port: ck", "引脚表"),
        ("reset: {port: rst_n, active: low}", "reset: {port: miso, active: low}", "输入"),
        ("name: enc_b, dir: in", "name: enc_a, dir: in", "写了两次"),
        ("name: miso, dir: out", "name: miso, dir: output", "out"),
        ("addr: 0x02", "addr: 0x01", "重了"),
        ('bits: "7:4"', 'bits: "4:7"', "大的在前"),
        ('bits: "7:4"', 'bits: "7:2"', "重叠"),
        ("access: w1c", "access: wo", "只读"),
        ("supply_v: 1.8", "supply_v: yes", "大于 0"),
        ("clock: {port: clk", "clock: {port: [clk]", "引脚表"),
        ("blocks: []", "blocks: [{id: [1], type: x}]", "字母开头"),
        ("supply_v: 1.8", "suply_v: 1.8", "拼错"),
        ("source: handwritten", "source: blocks", "一块也没有"),
        ("files: [rtl/wq_encif.v]", "files: [../../x.v]", "外面"),
        ("files: [rtl/wq_encif.v]", "files: ['C:/x.v']", "外面"),
        ("nom_tt_025C_1v80", "typical", "工况名"),
        ("{value: 5, source: 示例值}", "{value: 5}", "source"),
        ("{value: 5, source: 示例值}", "{value: 0, source: 示例值}", "大于 0"),
        ("  reports: out/layout", "  waivers: [{item: T3, nets: [n1], reason: 懒得改, by: x}]", "只有 T6"),
        ("  reports: out/layout", "  waivers: [{item: T6, nets: [n1], reason: '', by: x}]", "原因"),
        ("rev: A", "rev: A\nrev: B", "写了两次"),
        ("spec:\n", "spec\n", "写法有错"),
    ],
)
def test_mistakes_are_named(old, new, says):
    assert old in TEXT
    text = TEXT.replace(old, new, 1)
    with pytest.raises(D.DesignError) as e:
        D.loads(text)
    msg = [p for p in e.value.problems if says in p]
    assert msg, e.value.problems
    line = int(re.match(r"第 (\d+) 行", msg[0]).group(1))
    changed = text[: TEXT.index(old)].count("\n") + 1
    assert abs(line - changed) <= 1, (line, changed)


def test_all_problems_at_once():
    with pytest.raises(D.DesignError) as e:
        D.loads(TEXT.replace("period_ns: 20", "period_ns: 5").replace("dir: out", "dir: x"))
    assert len(e.value.problems) == 2


@pytest.mark.parametrize("text", ["", "[]", "a: 1", "x"])
def test_junk_is_refused(text):
    with pytest.raises(D.DesignError):
        D.loads(text)


V2 = TEXT.replace("design/0.1", "design/0.2").replace("source: handwritten", "source: blocks")
BLOCKS = "blocks: [{id: f, type: sync_filter, params: {ways: 3}, ports: {d: [enc_a, '!enc_b', 0], len: 'regs.len[3:0]'}}]"


def test_blocks_and_wires_read():
    d = D.loads(V2.replace("blocks: []", BLOCKS).replace("name: miso, dir: out,", "name: miso, dir: out, from: f.q,"))
    assert d["blocks"][0]["ports"]["d"][1] == "!enc_b"


@pytest.mark.parametrize(
    "wire, says",
    [
     ("'a b'", "块名"), ("-1", "负"),
     ("[]", "有东西"), ("[[a]]", "套"), ("a.b.c", "块名"), ("1.5", "块名"), ("'x[a]'", "块名")],
)
def test_bad_wires_are_named(wire, says):
    with pytest.raises(D.DesignError, match=says):
        D.loads(V2.replace("blocks: []", "blocks: [{id: f, type: t, ports: {d: " + wire + "}}]"))


def test_old_format_cannot_use_blocks():
    with pytest.raises(D.DesignError, match="0.2"):
        D.loads(TEXT.replace("blocks: []", BLOCKS).replace("source: handwritten", "source: blocks"))


def test_only_outputs_say_where_from():
    with pytest.raises(D.DesignError, match="输出引脚"):
        D.loads(V2.replace("blocks: []", BLOCKS).replace("name: enc_a, dir: in,", "name: enc_a, dir: in, from: f.q,"))


def test_field_access_and_priority():
    with pytest.raises(D.DesignError, match="pulse"):
        D.loads(TEXT.replace('{bits: "0", zh: 计数使能', '{bits: "0", access: x, zh: 计数使能'))
    with pytest.raises(D.DesignError, match="留下事件"):
        D.loads(TEXT.replace('{bits: "0", zh: 计数使能', '{bits: "0", keep: x, zh: 计数使能'))
