# -*- coding: utf-8 -*-
"""证明两份代码功能相同：每个对应的寄存器和每个输出，从相同出发，任何输入下一拍都还相同（含复位）。

用在两处：功能块拼出来的芯片和手写的那份比；自动改坏以后没被抓到的，看是不是本来就不影响功能。"""

import os
import re
import subprocess
import tempfile

from . import formal, tools

NAME = re.compile(r"[A-Za-z_][\w.]*\Z")


def script(top, rename):
    for a, b in rename.items():
        if not NAME.match(a) or not NAME.match(b):
            raise ValueError("线名不合法：{} {}".format(a, b))
    names = "; ".join("rename {} {}".format(a, b) for a, b in rename.items())
    one = "read_verilog {f}.v; prep -flatten -top {top}; async2sync; {names}; opt_clean; design -stash {f}; "
    return (
        one.format(f="gold", top=top, names="cd {}; {}; cd ..".format(top, names) if names else "")
        + one.format(f="gate", top=top, names="")
        + "design -copy-from gold -as gold {top}; design -copy-from gate -as gate {top}; equiv_make gold gate equiv; "
        "hierarchy -top equiv; opt_clean; tee -q -o list.txt select -list t:$equiv; equiv_simple -undef; "
        "equiv_induct -undef -seq 2; equiv_status -assert"
    ).format(top=top)


def prove(gold, gate, top, rename=None, limit=600):
    """→ {result, points, unproven}。gold：原来的；gate：新的；rename：{原来的线名: 新的线名}"""
    if not tools.have("yosys"):
        return {"result": "unknown", "points": 0, "unproven": ["没装 Yosys"]}
    with tempfile.TemporaryDirectory(prefix="wqchip-equiv-") as d:
        for n, text in (("gold", gold), ("gate", gate)):
            with open(os.path.join(d, n + ".v"), "w", encoding="utf-8") as f:
                f.write(text)
        try:
            r = subprocess.run([tools.find("yosys"), "-p", script(top, rename or {})], cwd=d, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=limit)  # fmt: skip
        except subprocess.TimeoutExpired:
            return {"result": "unknown", "points": 0, "unproven": ["超时"]}
    text = r.stdout + r.stderr
    m = re.findall(r"Found (\d+) \$equiv cells in equiv:\s+Of those cells (\d+) are proven and (\d+) are unproven", text)
    if not m:
        raise RuntimeError("没比成：" + text.strip()[-800:])
    total, good, bad = map(int, m[-1])
    left = re.findall(r"Unproven \$equiv \S+: (.*)", text)
    return {"result": "pass" if bad == 0 and good == total and total else "unknown", "points": total, "unproven": left[:50]}


def same_when_reachable(gold, gate, top):
    """带着性质一起比：gold 里已证的性质排除掉到不了的状态，再看输出是不是永远相同。
    先连每个寄存器一起比；不行再只比输出、多看几拍（寄存器走的路不同，但从外面看不出差别）"""
    plain = re.sub(r"//[^\n]*", "", gold.split("`ifdef FORMAL")[0])
    regs = [n.strip() for line in re.findall(r"\breg\s*(?:\[[^\]]*\])?([^;]*);", plain) for n in line.split(",")]
    show = "expose {}; ".format(" ".join("w:" + n for n in regs))
    for expose, depth in ((True, 3), (False, 18)):
        script = "read_verilog -sv -formal -DFORMAL gold.v; prep -flatten -top {t}; {a}rename {t} gold; design -stash a; "
        script += "read_verilog gate.v; prep -flatten -top {t}; {b}rename {t} gate; design -stash b; design -copy-from a gold; "
        script += "design -copy-from b gate; miter -equiv -make_assert -flatten gold gate both; prep -top both"
        script = script.format(t=top, a=show if expose else "", b=show if expose else "")
        try:
            if formal.always({"gold.v": gold, "gate.v": gate}, script, depth, 60):
                return True
        except RuntimeError:  # 改坏以后有寄存器整个没了，端口对不上：换下一种比法
            if not expose:
                raise
    return False
