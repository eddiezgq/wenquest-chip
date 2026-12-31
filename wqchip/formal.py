# -*- coding: utf-8 -*-
"""形式验证：代码里 `ifdef FORMAL 段写着性质，交给 Yosys 和 Z3 证。

分三遍：从复位开始查前几拍有没有反例；再用归纳法证以后永远成立；最后确认“应当走得到”的情形真走得到
（走不到，性质就可能是空话）。证不完、超时、没装工具，一律“未知”，不算通过。

性质写成带名字的 assert，走得到的情形写成带名字的 cover，名字都用英文。"""

import os
import re
import subprocess
import tempfile

from . import tools

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"
TAIL = (
    "memory_map; async2sync; chformal -lower; chformal -assume -early; opt_clean; formalff -setundef -clk2ff -ff2anyinit; opt_clean; "
    "setundef -undriven -anyseq; opt -keepdc -fast; opt_clean; {keep}; write_smt2 -wires {out}"
)
PREP = "read_verilog -sv -formal -DFORMAL {define} m.v; prep -flatten -top {top}; " + TAIL
LABEL = re.compile(r"\b([A-Za-z_]\w*)\s*:\s*(assert|cover)\s*\(")
STATUS = re.compile(r"Status: (\w+)", re.I)


def names(verilog):
    """→ (assert 的名字, cover 的名字)"""
    code = re.sub(r"//[^\n]*", "", verilog)
    found = LABEL.findall(code)
    return [n for n, k in found if k == "assert"], [n for n, k in found if k == "cover"]


def _run(cmd, cwd, limit):
    """→ 输出；超时返回 None"""
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit,
                           env=tools.env())  # fmt: skip
    except subprocess.TimeoutExpired:
        return None
    return r.stdout + r.stderr


def _status(text):
    m = STATUS.findall(text)
    return m[-1].lower() if m else None


def _mentioned(text, labels):
    lines = [x for x in (text or "").split("\n") if "Assert failed" in x or "Reached cover" in x]
    return {n for n in labels for x in lines if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", x)}


def prove(verilog, top, depth=12, cover_depth=None, limit=300):
    """→ [{name, kind, result, note}]。depth：归纳法看几拍；cover_depth：走到那些情形最多几拍"""
    asserts, covers = names(verilog)
    rows = [{"name": n, "kind": k, "result": UNKNOWN} for k, ns in (("assert", asserts), ("cover", covers)) for n in ns]
    if len({r["name"] for r in rows}) != len(rows):
        raise ValueError("性质重名")
    if not asserts:
        return rows

    def mark(kind, result, only=None, note=None):
        for r in rows:
            if r["kind"] == kind and (only is None or r["name"] in only):
                r["result"] = result
                r.pop("note", None)
                if note:
                    r["note"] = note

    if not all(tools.have(t) for t in ("yosys", "smtbmc", "z3")):
        mark("assert", UNKNOWN, note="没装 Yosys 或 Z3")
        mark("cover", UNKNOWN, note="没装 Yosys 或 Z3")
        return rows
    with tempfile.TemporaryDirectory(prefix="wqchip-formal-") as d:
        with open(os.path.join(d, "m.v"), "w", encoding="utf-8") as f:
            f.write(verilog)
        # 第三遍可以带引导（ifdef GUIDE 里的 assume，比如“主机按正常节奏给时钟”）：限制多了只会更难走到，不会把空话放过去
        for kind, define in (("a", ""), ("c", "-DGUIDE")):
            out, drop = kind + ".smt2", "chformal -{} -remove".format("cover" if kind == "a" else "assert")
            r = subprocess.run([tools.find("yosys"), "-q", "-p",
                                PREP.format(top=top, keep=drop, out=out, define=define)], cwd=d,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")  # fmt: skip
            if r.returncode:
                raise RuntimeError("代码读不进来：" + (r.stderr or r.stdout).strip()[-800:])
        smt = [tools.find("smtbmc"), "-s", "z3", "--noprogress"]
        text = _run(smt + ["--presat", "--keep-going", "-t", str(depth), "a.smt2"], d, limit)
        if text is None:
            mark("assert", UNKNOWN, note="超时")
        elif _status(text) == "failed" and _mentioned(text, asserts):
            bad = _mentioned(text, asserts)
            steps = re.findall(r"in step (\d+)\.\.", text[: text.index("Assert failed")])
            mark("assert", UNKNOWN, note="别的性质不成立，没接着证")
            mark("assert", FAIL, bad, "第 {} 拍有反例".format(steps[-1]) if steps else "有反例")
        elif _status(text) == "passed":
            text = _run(smt + ["-i", "-t", str(depth), "a.smt2"], d, limit)
            if text is not None and _status(text) == "passed":
                mark("assert", PASS)
            else:
                stuck = "、".join(sorted(_mentioned(text, asserts)))
                mark("assert", UNKNOWN, note="超时" if text is None else "归纳没证完，卡在 " + (stuck or "?"))
        else:
            raise RuntimeError("求解器没给结论：" + text.strip()[-800:])
        if covers:
            text = _run(smt + ["-c", "-t", str(cover_depth or 4 * depth), "c.smt2"], d, limit)
            mark("cover", UNKNOWN, note="超时" if text is None else "这么多拍里没走到")
            mark("cover", PASS, _mentioned(text, covers))
    return rows


def always(files, script, depth=3, limit=300):
    """自己写读入脚本的证明：里面的 assert 是不是从复位起永远成立 → True、False（没证出来也是 False）"""
    with tempfile.TemporaryDirectory(prefix="wqchip-formal-") as d:
        for name, text in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        script += "; " + TAIL.format(keep="chformal -cover -remove", out="a.smt2")
        r = subprocess.run([tools.find("yosys"), "-q", "-p", script], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise RuntimeError("代码读不进来：" + (r.stderr or r.stdout).strip()[-800:])
        smt = [tools.find("smtbmc"), "-s", "z3", "--noprogress", "-t", str(depth)]
        return all(_status(_run(smt + more + ["a.smt2"], d, limit) or "") == "passed" for more in ([], ["-i"]))


def result(rows):
    states = {r["result"] for r in rows}
    return FAIL if FAIL in states else PASS if states == {PASS} else UNKNOWN
