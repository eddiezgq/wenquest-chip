# -*- coding: utf-8 -*-
"""给功能块库做入库检查，结果记进 wqchip/data/library.json：
三组参数各跑随机仿真（代码和参考模型逐拍比）和形式验证；再自动改坏若干处，看查不查得出（X2 细则 D2、D3）。

用法：python -m wqchip.qualify [块名…]      检查并更新记录
测试会核对记录里的指纹：块的代码改过、没重新检查，就报红。"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

from . import cosim, equiv, estimate, formal, tools
from .blocks import LIBRARY

HERE = os.path.dirname(os.path.abspath(__file__))
RECORD = os.path.join(HERE, "data", "library.json")
MUTANTS = 40
CYCLES = 6000


def fingerprint(cls):
    """这块的检查结果取决于哪些代码"""
    h = hashlib.sha256()
    for name in ("blocks/{}.py".format(cls.TYPE), "blocks/base.py", "formal.py"):
        with open(os.path.join(HERE, name), "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _yosys(cwd, script):
    r = subprocess.run([tools.find("yosys"), "-q", "-p", script], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")  # fmt: skip
    if r.returncode:
        raise RuntimeError("改坏这一步没跑成：" + (r.stderr or r.stdout).strip()[-600:])


def mutants(b, count, seed=1):
    """→ (带选择信号的代码, 选择信号的位宽, 每处改了什么)。mutsel 等于几，就是第几处坏了；0 是没坏"""
    width = (count + 1).bit_length()
    with tempfile.TemporaryDirectory(prefix="wqchip-mutate-") as d:
        with open(os.path.join(d, "m.v"), "w", encoding="utf-8") as f:
            f.write(b.verilog("m"))
        prep = "read_verilog m.v; prep -flatten -top m; "
        _yosys(d, prep + "mutate -list {} -seed {} -ctrl mutsel {} 1 -o list.txt".format(count, seed, width))
        with open(os.path.join(d, "list.txt"), encoding="utf-8") as f:
            what = [ln.strip() for ln in f if ln.strip()]
        _yosys(d, prep + "script list.txt; opt_clean; write_verilog -noattr bad.v")
        with open(os.path.join(d, "bad.v"), encoding="utf-8") as f:
            return f.read(), width, what


def describe(note, source):
    """改坏的说明 → “怎么改、第几位、源代码哪一句”，不写行号，免得代码上下挪动就对不上"""
    mode, bit = re.search(r"-mode (\w+)", note).group(1), re.search(r"-portbit (\d+)", note).group(1)
    line, a, b = re.findall(r"-src m\.v:(\d+)\.(\d+)-\d+\.(\d+)", note)[-1]
    return "{} [{}] {}".format(mode, bit, source.split("\n")[int(line) - 1].encode()[int(a) - 1 : int(b) - 1].decode(errors="replace"))


def survive(b, words, count=MUTANTS):
    """→ {total, by_sim, by_formal, harmless, missed:[说明]}"""
    source = b.verilog("m")
    code, width, what = mutants(b, count)
    ins = [("rst_n", 1), ("mutsel", width)] + [(p.name, p.width) for p in b.inputs()]
    outs = [(p.name, p.width) for p in b.outputs()]
    want = b.model_run(words)
    out = {"total": len(what), "by_sim": 0, "by_formal": 0, "harmless": 0, "excused": [], "missed": []}
    if cosim.differences(cosim.run(code, "m", ins, outs, [dict(w, mutsel=0) for w in words]), want):
        raise RuntimeError("没改坏的那份就和模型对不上")
    for k, note in enumerate(what, 1):
        if cosim.differences(cosim.run(code, "m", ins, outs, [dict(w, mutsel=k) for w in words]), want):
            out["by_sim"] += 1
            continue
        fixed = code.replace("input [{}:0] mutsel;".format(width - 1), "").replace("wire [{}:0] mutsel;".format(width - 1),
                             "wire [{}:0] mutsel = {}'d{};".format(width - 1, width, k)).replace("mutsel, ", "").replace(", mutsel", "")  # fmt: skip
        if equiv.prove(b.verilog("m"), fixed, "m")["result"] == "pass":
            out["harmless"] += 1
        else:
            told = describe(note, source)
            if told in b.EXCUSED:
                out["excused"].append({"change": told, "why": b.EXCUSED[told]})
            else:
                out["missed"].append(told)
    return out


def one(cls, say=print):
    rec = {"fingerprint": fingerprint(cls), "sets": []}
    for p in cls.SETS:
        b = cls(p)
        bad = sum(len(cosim.block(b, b.random_run(seed, CYCLES))) for seed in (1, 2))
        rows = formal.prove(b.verilog("m"), "m", b.DEPTH, b.COVER, 900)
        if {r["name"] for r in rows} != set(b.PROPS):
            raise RuntimeError("{}：性质和说明对不上 {}".format(cls.TYPE, {r["name"] for r in rows} ^ set(b.PROPS)))
        rec["sets"].append({"params": b.p, "sim_cycles": 2 * CYCLES, "sim_differences": bad, "properties": len(rows),
                            "formal": formal.result(rows), "open": [r["name"] for r in rows if r["result"] != "pass"]})  # fmt: skip
    b = cls(cls.SETS[1])
    rec["mutation"] = survive(b, b.random_run(3, CYCLES))
    rec["estimate"] = estimate.run([b.verilog("m")], "m")
    rec["result"] = "pass" if (
        all(s["sim_differences"] == 0 and s["formal"] == "pass" for s in rec["sets"])
        and rec["mutation"]["total"] >= 20 and not rec["mutation"]["missed"]
    ) else "fail"  # fmt: skip
    m = rec["mutation"]
    say("{:<12} {}  性质 {}  改坏 {}：仿真抓到 {}，不影响功能 {}，写明原因 {}，漏掉 {}；{:.0f} µm²，{:.0f} MHz".format(
        cls.TYPE, rec["result"], "/".join(str(s["properties"]) for s in rec["sets"]), m["total"], m["by_sim"], m["harmless"],
        len(m["excused"]), m["missed"] or 0, rec["estimate"]["area_um2"], rec["estimate"]["max_mhz"]), flush=True)  # fmt: skip
    return rec


def main():
    names = sys.argv[1:] or list(LIBRARY)
    rec = {}
    if os.path.exists(RECORD):
        with open(RECORD, encoding="utf-8") as f:
            rec = json.load(f)
    for n in names:
        rec[n] = one(LIBRARY[n])
    rec = {n: rec[n] for n in LIBRARY if n in rec}
    with open(RECORD, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return 0 if all(r["result"] == "pass" for r in rec.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
