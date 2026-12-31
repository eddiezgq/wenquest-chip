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
    r = subprocess.run([*tools.cmd("yosys"), "-q", "-p", script], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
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
    """改坏的说明 → “怎么改、哪个信号第几位、源代码哪一句”，不写行号，免得代码上下挪动就对不上"""
    def of(key):
        m = re.search("-{} (\\S+)".format(key), note)
        return m.group(1) if m else "?"

    line, a, b = re.findall(r"-src m\.v:(\d+)\.(\d+)-\d+\.(\d+)", note)[-1]
    text = source.split("\n")[int(line) - 1].encode()[int(a) - 1 :].decode(errors="replace").split("  //")[0].strip()
    where = "{}[{}]".format(of("wire"), of("wirebit")) if "-wire " in note else "{}[{}]".format(of("port"), of("portbit"))
    return "{} {} | {}".format(of("mode"), where, text)


def caught_by_proof(b, source, bad):
    """把性质接到改坏的电路上重新证：证不过就是抓到了（那样的芯片 S2 过不了）"""
    consts = "\n".join(re.findall(r"^ *localparam [^\n]*", source, re.M))
    asserts = source[source.index("`ifdef FORMAL") : source.rindex("endmodule")]
    text = bad[: bad.rindex("endmodule")] + consts + "\n" + asserts + "endmodule\n"
    try:
        rows = formal.prove(text, "m", b.DEPTH, 1, 120)
    except RuntimeError:  # 改坏以后有的内部信号没了，接不上
        return False
    return any(r["result"] != "pass" for r in rows if r["kind"] == "assert")


def survive(b, words, count=MUTANTS):
    """→ {total, by_sim, by_proof, harmless, excused, missed:[说明]}"""
    source = b.verilog("m")
    code, width, what = mutants(b, count)
    ins = [("rst_n", 1), ("mutsel", width)] + [(p.name, p.width) for p in b.inputs()]
    outs = [(p.name, p.width) for p in b.outputs()]
    more = [b.random_run(4, CYCLES), b.random_run(5, 15 * CYCLES)]  # 第一串没抓到的，再换一串，再来一串很长的
    tries = [(w, b.model_run(w)) for w in [words] + more]
    want = tries[0][1]
    out = {"total": len(what), "by_sim": 0, "by_proof": 0, "harmless": 0, "excused": [], "missed": []}
    if cosim.differences(cosim.run(code, "m", ins, outs, [dict(w, mutsel=0) for w in words]), want):
        raise RuntimeError("没改坏的那份就和模型对不上")
    for k, note in enumerate(what, 1):
        if any(cosim.differences(cosim.run(code, "m", ins, outs, [dict(w, mutsel=k) for w in ws]), good) for ws, good in tries):
            out["by_sim"] += 1
            continue
        fixed = code.replace("input [{}:0] mutsel;".format(width - 1), "").replace("wire [{}:0] mutsel;".format(width - 1),
                             "wire [{}:0] mutsel = {}'d{};".format(width - 1, width, k)).replace("mutsel, ", "").replace(", mutsel", "")  # fmt: skip
        told = describe(note, source)
        if equiv.prove(source, fixed, "m")["result"] == "pass":
            out["harmless"] += 1
        elif caught_by_proof(b, source, fixed):
            out["by_proof"] += 1
        elif equiv.same_when_reachable(source, fixed, "m"):
            out["harmless"] += 1
        elif told in b.EXCUSED:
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
    say("{:<12} {}  性质 {}  改坏 {}：仿真抓到 {}，证明抓到 {}，不影响功能 {}，写明原因 {}，漏掉 {}；{:.0f} µm²，{:.0f} MHz".format(
        cls.TYPE, rec["result"], "/".join(str(s["properties"]) for s in rec["sets"]), m["total"], m["by_sim"], m["by_proof"], m["harmless"],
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
        rec = {k: rec[k] for k in LIBRARY if k in rec}
        with open(RECORD, "w", encoding="utf-8", newline="\n") as f:  # 做完一块存一块，中途断了不白做
            json.dump(rec, f, ensure_ascii=False, indent=1)
            f.write("\n")
    return 0 if all(r["result"] == "pass" for r in rec.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
