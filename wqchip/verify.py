# -*- coding: utf-8 -*-
"""给整颗芯片做形式验证：每一块按这颗芯片的实际参数重新证一遍；有手写参考的，再证明功能相同。
结果写到 out/formal/summary.json，签核判定的 S2 读它。

用法：python -m wqchip.verify 设计目录"""

import json
import os
import sys

from . import equiv, formal, inputs
from .chip import Chip
from .schema import design as D

SAME = "same_as_reference"


def block(b, name="m", limit=600):
    """一块 → 逐条性质的结果"""
    return formal.prove(b.verilog(name), name, b.DEPTH, b.COVER, limit)


def chip(root, say=lambda _: None):
    d = D.load(root)
    c = Chip(d)
    with open(os.path.join(root, d["code"]["files"][0]), encoding="utf-8") as f:
        code = f.read()
    if code != c.verilog():
        raise D.DesignError(["代码不是由 design.yaml 生成的那份，先跑 python -m wqchip.chip " + root])
    rows = []
    for k, b in c.blocks.items():
        got = block(b)
        say("{:<8}{:<14}{} 条  {}".format(k, b.TYPE, len(got), formal.result(got)))
        rows += [dict(r, name=k + "." + r["name"], block=b.TYPE, what={"zh": b.PROPS[r["name"]][0], "en": b.PROPS[r["name"]][1]})
                 for r in got]  # fmt: skip
    ref = d["code"].get("reference")
    if ref:
        with open(os.path.join(root, ref["file"]), encoding="utf-8") as f:
            got = equiv.prove(f.read(), code, d["code"]["top"], ref["rename"])
        say("和手写的比   {} 个对应点  {}".format(got["points"], got["result"]))
        rows.append({"name": SAME, "kind": "equivalence", "result": got["result"], "points": got["points"],
                     "what": {"zh": "和手写的参考代码功能相同", "en": "Same behaviour as the hand-written reference"}})  # fmt: skip
    return {"tools": ["Yosys", "Z3"], "properties": rows, "result": formal.result(rows)}


def main():
    root = sys.argv[1]
    try:
        r = chip(root, print)
    except D.DesignError as e:
        print("\n".join(e.problems))
        return 3
    out = os.path.join(root, "out", "formal")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if os.path.isdir(os.path.join(root, "out")):
        inputs.record(root, ["formal"])
    n = sum(1 for x in r["properties"] if x["result"] == "pass")
    print("共 {} 条，证完 {} 条：{}".format(len(r["properties"]), n, r["result"]))
    return 0 if r["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
