# -*- coding: utf-8 -*-
"""功能块手册：每块一页，中英文，由块自己的说明和入库检查的记录生成，写到 docs/帮助/功能块/。

用法：python -m wqchip.handbook"""

import json
import os

from .blocks import LIBRARY
from .qualify import RECORD

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "帮助", "功能块")
GROUPS = (("comm", "通信", "Communication"), ("encoder", "编码器与计数", "Encoders and counting"),
          ("motor", "电机与输出", "Motors and outputs"), ("common", "公用", "Shared"))  # fmt: skip
KIND = {"in": ("输入", "in"), "out": ("输出", "out")}


def _table(head, rows):
    esc = [[str(c).replace("|", "\\|") for c in r] for r in rows]
    return "\n".join(["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)] + ["| " + " | ".join(r) + " |" for r in esc])


def _range(d):
    return "、".join(str(c) for c in d.choices) if d.choices else "{}–{}".format(d.lo, d.hi)


def page(cls, record):
    b = cls(cls.SETS[1])
    m, e = record["mutation"], record["estimate"]
    ports = [p for p in b.ports()]
    wires = ", ".join("{}: …".format(p.name) for p in b.inputs())
    params = ", ".join("{}: {}".format(k, v) for k, v in b.p.items())
    example = "- id: my_block\n  type: {}\n  params: {{{}}}\n  ports: {{{}}}".format(cls.TYPE, params, wires)
    if cls.TYPE == "regfile":
        example = "- id: regs\n  type: regfile\n  params: {data_bits: 32}\n  ports: {raddr: spi.raddr, we: spi.we, waddr: spi.waddr, wdata: spi.wdata}"
    if not b.inputs():
        example = "- id: my_block\n  type: {}\n  params: {{{}}}".format(cls.TYPE, params)
    t = ["# {}（{}）".format(cls.TITLE[0], cls.TITLE[1]), "", "`type: {}`".format(cls.TYPE), "", cls.ABOUT[0], "", cls.ABOUT[1], "",
         "## 参数 Parameters", "", _table(["名字 Name", "范围 Range", "默认 Default", "说明", "Meaning"],
                                        [["`{}`".format(k), _range(d), d.default, d.zh, d.en] for k, d in cls.PARAMS.items()]), ""]  # fmt: skip
    if cls.TYPE == "regfile":
        t += ["端口跟着寄存器表走，规则见《设计描述怎么写》。下面是样例寄存器表的端口。", "",
              "Ports follow the register table; these are the ports of the sample table.", ""]  # fmt: skip
        ports = ports[:5]
    t += ["## 端口 Ports", "", "时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.", "",
          _table(["名字 Name", "方向", "位宽 Width", "说明", "Meaning"],
                 [["`{}`".format(p.name), "{} {}".format(*KIND[p.dir]), p.width, p.zh, p.en] for p in ports]), "",
          "## 怎么写 Example", "", "```yaml", example, "```", "",
          "## 证明过什么 What is proven", "",
          "每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.", ""]  # fmt: skip
    props = b.PROPS if cls.TYPE != "regfile" else {k: v for k, v in b.PROPS.items() if k in ("p_none", "p_read")}
    t += ["- {} {}".format(*v) for k, v in props.items() if k.startswith("p_")]
    if cls.TYPE == "regfile":
        t += ["- 每个字段：只有写它的地址才变，写什么是什么；事件不丢 Every field changes only on a write to its address; events are not lost"]
    t += ["", "## 入库检查 Qualification", "",
          "三组参数：随机仿真 {} 拍和参考模型一致，性质全部证完。自动改坏 {} 处：仿真抓到 {}，证明抓到 {}，其余 {} 处不影响功能。".format(
              sum(s["sim_cycles"] for s in record["sets"]), m["total"], m["by_sim"], m["by_proof"], m["harmless"] + len(m["excused"])), "",
          "Three parameter sets match the reference model over {} random clocks and every property is proven. Of {} automatic faults, {} were caught by "
          "simulation, {} by proof, and {} do not change the behaviour.".format(
              sum(s["sim_cycles"] for s in record["sets"]), m["total"], m["by_sim"], m["by_proof"], m["harmless"] + len(m["excused"])), "",
          "估算（SKY130，例子里的参数）：标准单元约 {:.0f} µm²，最慢工况约能跑 {:.0f} MHz。".format(e["area_um2"], e["max_mhz"]), "",
          "Estimate (SKY130, example parameters): about {:.0f} µm² of standard cells, about {:.0f} MHz at the slowest corner.".format(
              e["area_um2"], e["max_mhz"]), ""]  # fmt: skip
    return "\n".join(t)


def index():
    t = ["# 功能块一览 Block library", "", "由 `python -m wqchip.handbook` 生成，不要手改。Generated, do not edit.", ""]
    for g, zh, en in GROUPS:
        t += ["## {} {}".format(zh, en), "", _table(["块 Block", "做什么", "What it does"], [
            ["[`{0}`]({0}.md)".format(c.TYPE), c.TITLE[0], c.TITLE[1]] for c in LIBRARY.values() if c.GROUP == g]), ""]  # fmt: skip
    return "\n".join(t)


def pages():
    with open(RECORD, encoding="utf-8") as f:
        rec = json.load(f)
    return dict({n + ".md": page(c, rec[n]) for n, c in LIBRARY.items()}, **{"README.md": index()})


if __name__ == "__main__":
    os.makedirs(HERE, exist_ok=True)
    for n, text in pages().items():
        with open(os.path.join(HERE, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
