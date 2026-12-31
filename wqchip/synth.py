# -*- coding: utf-8 -*-
"""综合：Verilog → 通用逻辑门，数出门和触发器。不挑工艺，只用来核对和估大小；真正的面积、速度看版图报告。

用法：python -m wqchip.synth 文件.v 顶层名"""

import json
import os
import re
import subprocess
import sys
import tempfile

from . import tools


def run(files, top):
    """→ {cells: 总数, flipflops: 触发器数, latches: 锁存器数, by_kind: {类型: 个数}}"""
    if not re.fullmatch(r"[A-Za-z_]\w*", top):
        raise ValueError("顶层名不合法：" + top)
    with tempfile.TemporaryDirectory() as d:
        names = []
        for i, f in enumerate(files):  # 拷进临时目录再读：路径里有空格、中文也不怕
            names.append("src{}.v".format(i))
            with open(f, encoding="utf-8") as a, open(os.path.join(d, names[-1]), "w", encoding="utf-8") as b:
                b.write(a.read())
        script = "read_verilog {}; synth -top {} -flatten; tee -q -o stat.json stat -json".format(" ".join(names), top)
        r = subprocess.run([*tools.cmd("yosys"), "-q", "-p", script], cwd=d, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")  # fmt: skip
        if r.returncode:
            raise RuntimeError("综合没成：" + (r.stderr or r.stdout).strip()[-600:])
        with open(os.path.join(d, "stat.json"), encoding="utf-8") as f:
            kinds = json.load(f)["design"]["num_cells_by_type"]
    return {
        "cells": sum(kinds.values()),
        "flipflops": sum(n for k, n in kinds.items() if re.search("DFF", k)),
        "latches": sum(n for k, n in kinds.items() if re.search("DLATCH|_SR_", k)),
        "by_kind": dict(sorted(kinds.items())),
    }


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1:-1], sys.argv[-1]), ensure_ascii=False, indent=1))
