# -*- coding: utf-8 -*-
"""一颗芯片的判定报告：读设计描述和跑出来的报告，逐项判，说能不能流片。

用法：python -m wqchip.report 设计目录 [--lang en] [--json 文件]
退出码：0 能流片，1 不能，2 还不知道，3 设计描述有错"""

import argparse
import json
import os
import sys

import yaml

from . import inputs
from .checks import signoff
from .schema import design as D

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MARK = {"zh": {"pass": "通过  ", "fail": "不通过", "unknown": "未知  "},
        "en": {"pass": "PASS   ", "fail": "FAIL   ", "unknown": "UNKNOWN"}}


def _json(path):
    """读不到、读坏了都当没有（判定会给“未知”）"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def process(name):
    path = os.path.join(DATA, name + ".yaml")
    if not D.IDENT.match(name) or not os.path.exists(path):
        raise D.DesignError(["implementation.process：还没有 {} 的工艺数据".format(name)])
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def gather(root, design):
    code, impl = design["code"], design["implementation"]
    kinds = ("sim", "gate_sim", "formal", "layout")

    def at(rel):
        return _json(os.path.join(root, rel)) if rel else None

    reports = impl.get("reports")
    return {
        "metrics": at(reports + "/metrics.json") if reports else None,
        "sim": at(code.get("sim")),
        "gate_sim": at(code.get("gate_sim")),
        "formal": at("out/formal/summary.json"),
        "density": at(reports + "/density.json") if reports else None,
        "unannotated": at(reports + "/unannotated.json") if reports else None,
        "recorded": at(inputs.RECORD),
        "now": {k: inputs.now(root, design, k) for k in kinds},
    }


def make(root):
    d = D.load(root)
    r = signoff.judge(d, process(d["implementation"]["process"]), gather(root, d))
    return dict(r, design=d["name"], rev=d["rev"], title=d["title"], notice=d["notice"])


def text(r, lang):
    out = ["{}  {}".format(r["title"][lang], r["rev"]), r["verdict"][lang], ""]
    order = {"fail": 0, "unknown": 1, "pass": 2}
    for i in sorted(r["items"], key=lambda i: order[i["result"]]):
        out.append("{} {}  {}{}{}".format(MARK[lang][i["result"]], i["id"], i["name"][lang], "：" if lang == "zh" else ": ",
                                          i["why"][lang]))  # fmt: skip
    return "\n".join(out + ["", r["notice"][lang]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    ap.add_argument("--json")
    a = ap.parse_args()
    try:
        r = make(a.root)
    except D.DesignError as e:
        print("\n".join(e.problems))
        return 3
    print(text(r, a.lang))
    if a.json:
        with open(a.json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    return {"pass": 0, "fail": 1, "unknown": 2}[r["result"]]


if __name__ == "__main__":
    sys.exit(main())
