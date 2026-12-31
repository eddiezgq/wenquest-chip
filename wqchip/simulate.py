# -*- coding: utf-8 -*-
"""整颗芯片的逐拍仿真：设计目录里的 cases.py 给出几组激励，代码（或布线后的门级网表）和参考模型逐拍比每个输出引脚。

用法：python -m wqchip.simulate 设计目录                                      查代码，结果写 out/sim/summary.json
      python -m wqchip.simulate 设计目录 --netlist 网表.v --cells 单元库目录 --out 目录   查布线后的网表"""

import argparse
import importlib.util
import json
import os
import sys

from . import cosim, inputs
from .chip import Chip
from .schema import design as D

CELLS = ("primitives.v", "sky130_fd_sc_hd.v")


def cases(root):
    """→ {用例名: [每拍 {引脚: 值}]}"""
    spec = importlib.util.spec_from_file_location("wqchip_cases", os.path.join(root, "cases.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.cases()


def run(root, netlist=None, cells=None, say=lambda _: None):
    d = D.load(root)
    c = Chip(d)
    clk = d["spec"]["clock"]["port"]
    ins = [(p["name"], 1) for p in d["spec"]["pins"] if p["dir"] == "in" and p["name"] != clk]
    outs = [(p["name"], 1) for p in d["spec"]["pins"] if p["dir"] == "out"]
    extra = ()
    with open(netlist or os.path.join(root, d["code"]["files"][0]), encoding="utf-8") as f:
        code = f.read()
    if netlist:
        extra = ["-DFUNCTIONAL", "-DUNIT_DELAY=#0.01"] + [os.path.abspath(os.path.join(cells, n)) for n in CELLS]
    rows = []
    for name, words in cases(root).items():
        bad = cosim.differences(cosim.run(code, d["code"]["top"], ins, outs, words, extra, clk=clk), c.run(words))
        rows.append({"name": name, "cycles": len(words), "mismatches": len(bad), "first": list(bad[0]) if bad else None})
        say("{}  {} 拍  {}".format(name, len(words), "一致" if not bad else "第 {} 拍 {}：代码 {}，模型 {}".format(*bad[0])))
    return {"cases": rows, "pass": bool(rows) and all(r["mismatches"] == 0 for r in rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--netlist")
    ap.add_argument("--cells")
    ap.add_argument("--out")
    a = ap.parse_args()
    r = run(a.root, a.netlist, a.cells, print)
    out = a.out or os.path.join(a.root, "out", "sim")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if not a.netlist and not a.out:
        inputs.record(a.root, ["sim"])
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
