# -*- coding: utf-8 -*-
"""面积和速度的估算：用工艺库的单元表综合一遍，再乘上由真版图定出的系数。只是估算，真数以版图报告为准。

用法：python -m wqchip.estimate 设计目录"""

import gzip
import json
import os
import re
import subprocess
import sys
import tempfile

import yaml

from . import tools
from .schema import design as D

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SCRIPT = (
    "{reads}; synth -top {top} -flatten; dfflibmap -liberty c.lib; abc -liberty c.lib -D 5000 -script +strash;&get,-n;&dch,-f;&nf;"
    "&put;buffer;upsize,-D,5000;dnsize,-D,5000;stime,-p; opt_clean; stat -liberty c.lib"
)


def run(sources, top, process="sky130A"):
    """sources：几份代码的内容。→ {cells, synth_area_um2, area_um2（版图里标准单元约多大）, delay_ns, max_mhz（最慢工况约能跑多快）}"""
    if not D.IDENT.match(top) or not D.IDENT.match(process):
        raise ValueError("名字不合法")
    with open(os.path.join(DATA, process + ".yaml"), encoding="utf-8") as f:
        k = yaml.safe_load(f)["estimate"]
    with tempfile.TemporaryDirectory(prefix="wqchip-estimate-") as d:
        with gzip.open(os.path.join(DATA, process + ".lib.gz")) as a, open(os.path.join(d, "c.lib"), "wb") as b:
            b.write(a.read())
        for i, text in enumerate(sources):
            with open(os.path.join(d, "s{}.v".format(i)), "w", encoding="utf-8") as f:
                f.write(text)
        reads = "; ".join("read_verilog s{}.v".format(i) for i in range(len(sources)))
        r = subprocess.run([tools.find("yosys"), "-p", SCRIPT.format(reads=reads, top=top)], cwd=d, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")  # fmt: skip
    text = r.stdout + r.stderr
    area = re.findall(r"Chip area for (?:top )?module '\\\S+': ([\d.]+)", text)
    delay = re.findall(r"Delay =\s*([\d.]+) ps", text)
    cells = re.findall(r"^\s*(\d+)\s+\S+\s+cells$", text, re.M)
    if r.returncode or not area or not delay or not cells:
        raise RuntimeError("估算没跑成：" + text.strip()[-600:])
    ns = float(delay[-1]) / 1000
    return {
        "cells": int(cells[-1]),
        "synth_area_um2": round(float(area[-1]), 1),
        "area_um2": round(float(area[-1]) * k["area"], 1),
        "delay_ns": round(ns, 3),
        "max_mhz": round(1000 / (ns * k["delay"]), 1),
    }


def main():
    d = D.load(sys.argv[1])
    texts = []
    for name in d["code"]["files"]:
        with open(os.path.join(sys.argv[1], name), encoding="utf-8") as f:
            texts.append(f.read())
    r = run(texts, d["code"]["top"], d["implementation"]["process"])
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print("估算：标准单元约 {:.0f} µm²，最慢工况约能跑到 {:.0f} MHz".format(r["area_um2"], r["max_mhz"]))


if __name__ == "__main__":
    main()
