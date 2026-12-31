# -*- coding: utf-8 -*-
"""指纹：一份结果是用哪几个文件跑出来的。跑完记一次，判定时再算一次，对不上就说明结果过期了。

用法（跑完仿真或版图以后）：python -m wqchip.inputs 设计目录 sim|gate_sim|layout [--out 文件]"""

import argparse
import hashlib
import json
import os
import sys

from .schema import design as D

RECORD = "out/inputs.json"


def _digest(path):
    with open(path, "rb") as f:  # 换行统一，Windows 上签出的文件指纹也一样
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def files(design, kind):
    code = design["code"]
    out = list(code["files"])
    if kind in ("sim", "gate_sim"):
        out += ["cases.py"] + ([code["model"]] if "model" in code else [])
    if kind == "formal" and "reference" in code:
        out.append(code["reference"]["file"])
    if kind in ("gate_sim", "layout"):
        out.append("flow/config.json")
    return out


def now(root, design, kind):
    """→ {文件: 指纹}；少一个文件就返回 None"""
    try:
        return {f: _digest(os.path.join(root, f)) for f in files(design, kind)}
    except FileNotFoundError:
        return None


def record(root, kinds, path=None):
    """跑完以后记一笔"""
    d = D.load(root)
    path = path or os.path.join(root, RECORD)
    rec = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
    for k in kinds:
        rec[k] = now(root, d, k)
        if rec[k] is None:
            raise FileNotFoundError("少文件，记不了 " + k)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("kinds", nargs="+", choices=("sim", "gate_sim", "formal", "layout"))
    ap.add_argument("--out")
    a = ap.parse_args()
    try:
        record(a.root, a.kinds, a.out)
    except FileNotFoundError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
