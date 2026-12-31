# -*- coding: utf-8 -*-
"""人点了确认 → 一颗芯片的设计目录，可以去出版图（X3 细则 D7）。没有确认人就不写。

确认前先照记录重放一遍：今天的检查还得全过。目录里留着 AI 的记录和谁在哪天确认的。

用法：python -m wqchip.ai.confirm 记录.json 目录 --by 谁"""

import argparse
import datetime
import json
import os
import sys

from .. import flow_config, inputs, simulate, verify
from . import answer, loop

NOTICE = {"zh": "示例设计，未流片，未经硅验证；AI 起草，由人确认", "en": "Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person"}
CASES = '''# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = {steps}


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
'''


class NotReady(RuntimeError):
    pass


def _write(root, name, text):
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _json(v):
    return json.dumps(v, ensure_ascii=False, indent=1) + "\n"


def confirm(rec, root, by, day=None, say=lambda _: None):
    """→ 结果。写好 design.yaml、代码、流程设置、用例，跑完仿真和形式验证；版图另跑"""
    if not str(by or "").strip():
        raise NotReady("要写明是谁确认的")
    if os.path.exists(root) and os.listdir(root):
        raise NotReady("目录 {} 不是空的，不覆盖".format(root))
    res = loop.run(rec["requirement"], loop.Replay(rec))
    if res["status"] != "ready":
        raise NotReady("这份记录现在过不了检查，不能确认：" + "；".join(res["problems"] or [res["status"]]))
    d = dict(res["design"], notice=dict(NOTICE), rev="A")
    _write(root, "design.yaml", answer.to_yaml(d).replace("等人确认。", "人已确认，见 ai/confirmed.json。", 1))
    d = answer.D.load(root)
    _write(root, d["code"]["files"][0], answer.Chip(d).verilog())
    _write(root, "flow/config.json", flow_config.text(d))
    _write(root, "cases.py", CASES.replace("{steps}", repr(res["demo"])))
    _write(root, "ai/record.json", _json(rec))
    _write(root, "ai/confirmed.json", _json({"by": by, "on": day or datetime.date.today().isoformat(), "drafted_by": rec["by"]}))
    sim = simulate.run(root, say=say)
    _write(root, "out/sim/summary.json", _json(sim))
    proof = verify.chip(root, say)
    _write(root, "out/formal/summary.json", _json(proof))
    inputs.record(root, ["sim", "formal"])
    if not sim["pass"] or proof["result"] != "pass":
        raise NotReady("写出来的芯片没过仿真或形式验证")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("record")
    ap.add_argument("root")
    ap.add_argument("--by", required=True)
    a = ap.parse_args()
    with open(a.record, encoding="utf-8") as f:
        rec = json.load(f)
    try:
        confirm(rec, a.root, a.by, say=print)
    except NotReady as e:
        print(e)
        return 1
    print("写好", a.root, "，可以去出版图了")
    return 0


if __name__ == "__main__":
    sys.exit(main())
