# -*- coding: utf-8 -*-
"""整颗芯片：按设计描述把功能块连起来 → 代码、参考模型。连线有错在这里就拦下，说清楚哪一块哪个口。

用法：python -m wqchip.chip 设计目录          重新生成代码
      python -m wqchip.chip 设计目录 --check  只看仓库里的代码是不是生成的那份"""

import argparse
import os
import re
import sys

from .blocks import LIBRARY, ParamError
from .blocks.base import ones, rng
from .schema import design as D
from .reserved import WORDS

REF = re.compile(r"(!?)([A-Za-z]\w*)(?:\.([A-Za-z]\w*))?(?:\[(\d+)(?::(\d+))?\])?\Z")
RESET_BLOCK = "clk_reset"  # 有这种块时，别的块都用它放出来的复位


class Wire:
    """一段来源：引脚或某块的输出，取哪几位，要不要取反；或者常数"""

    def __init__(self, src, lo, width, invert=False, value=None):
        self.src, self.lo, self.width, self.invert, self.value = src, lo, width, invert, value


class Chip:
    def __init__(self, design):
        self.d, self.problems = design, []
        spec = design["spec"]
        self.clk, self.rst = spec["clock"]["port"], spec["reset"]["port"]
        self.rst_low = spec["reset"]["active"] == "low"
        self.pins_in = [p["name"] for p in spec["pins"] if p["dir"] == "in" and p["name"] not in (self.clk, self.rst)]
        self.pins_out = [p for p in spec["pins"] if p["dir"] == "out"]
        self.blocks = {}
        for b in design["blocks"]:
            self._add(b, spec.get("registers", []))
        self._stop()
        self.width = {n: 1 for n in self.pins_in}  # 每个来源有多宽
        for k, b in self.blocks.items():
            for p in b.outputs():
                self.width[k + "." + p.name] = p.width
        self.used = set()
        self.conn = {}  # (块, 输入端口) → [Wire]
        for b in design["blocks"]:
            self._connect(b)
        self.outs = {}
        for p in self.pins_out:
            if "from" not in p:
                self.problems.append("引脚 {}：没写从哪来，加一条 from".format(p["name"]))
            else:
                self.outs[p["name"]] = self._wires(p["from"], 1, "引脚 {}".format(p["name"]))
        for n in self.pins_in:
            if n not in self.used:
                self.problems.append("引脚 {}：没有接到任何一块".format(n))
        self._stop()
        self._loops()
        self._stop()
        self.unused = sorted(k for k in self.width if k not in self.used and not k.endswith(".rst_out"))

    def _stop(self):
        if self.problems:
            raise D.DesignError(self.problems)

    def _add(self, b, registers):
        if b["type"] not in LIBRARY:
            self.problems.append("块 {}：没有 {} 这种块，现有：{}".format(b["id"], b["type"], "、".join(sorted(LIBRARY))))
            return
        if b["type"] in ("regfile", RESET_BLOCK) and any(x.TYPE == b["type"] for x in self.blocks.values()):
            self.problems.append("块 {}：{} 一颗芯片只能有一个".format(b["id"], b["type"]))
            return
        try:
            self.blocks[b["id"]] = LIBRARY[b["type"]](b.get("params"), registers if b["type"] == "regfile" else None)
        except ParamError as e:
            self.problems.append("块 {}：{}".format(b["id"], e))

    def _wires(self, v, width, where):
        """连线写法 → 一段段来源；位宽对不上就记一条"""
        items = v if isinstance(v, list) else [v]
        res = []
        for x in items:
            if isinstance(x, int):
                w = width if len(items) == 1 else 1
                if x > ones(w):
                    self.problems.append("{}：常数 {} 放不进 {} 位".format(where, x, w))
                    return []
                res.append(Wire(None, 0, w, value=x))
                continue
            inv, a, port, hi, lo = REF.match(x).groups()
            src = a + "." + port if port else a
            if src in (self.clk, self.rst):
                self.problems.append("{}：时钟和复位自动接，不能当普通信号用".format(where))
                return []
            if src not in self.width:
                have = [k.split(".")[1] for k in self.width if k.startswith(a + ".")]
                if port and a in self.blocks:
                    why = "块 {} 没有 {} 这个输出，有：{}".format(a, port, "、".join(have) or "（无）")
                else:
                    why = "没有 {} 这个{}".format(a, "块" if port else "输入引脚")
                self.problems.append("{}：{}".format(where, why))
                return []
            full = self.width[src]
            hi, lo = (full - 1, 0) if hi is None else (int(hi), int(lo if lo is not None else hi))
            if not full > hi >= lo:
                self.problems.append("{}：{} 只有 {} 位，取不到 [{}:{}]".format(where, src, full, hi, lo))
                return []
            self.used.add(src)
            res.append(Wire(src, lo, hi - lo + 1, bool(inv)))
        got = sum(w.width for w in res)
        if got != width:
            self.problems.append("{}：要 {} 位，接来的是 {} 位".format(where, width, got))
        return res

    def _connect(self, b):
        block, given = self.blocks[b["id"]], b.get("ports", {})
        ins = {p.name: p for p in block.inputs()}
        for k in given:
            if k not in ins:
                outs = [p.name for p in block.outputs()]
                why = "是输出，不用写" if k in outs else "没有这个输入，有：" + "、".join(ins)
                self.problems.append("块 {} 的端口 {}：{}".format(b["id"], k, why))
        for k, p in ins.items():
            where = "块 {} 的端口 {}".format(b["id"], k)
            if k not in given:
                self.problems.append("{}（{}）：悬空，没写从哪来".format(where, p.zh))
            else:
                self.conn[b["id"], k] = self._wires(given[k], p.width, where)

    def _loops(self):
        """组合逻辑绕成圈：一个输出当拍又影响到自己"""
        after = {}
        for k, b in self.blocks.items():
            for p in b.outputs():
                after[k + "." + p.name] = {w.src for i in p.comb for w in self.conn[k, i] if w.src and "." in w.src}
        done, path = set(), []

        def walk(n):
            if n in path:
                self.problems.append("信号绕成了圈：" + " ← ".join(path[path.index(n) :] + [n]))
                return
            if n in done:
                return
            path.append(n)
            for m in sorted(after[n]):
                walk(m)
                if self.problems:
                    return
            path.pop()
            done.add(n)

        for n in sorted(after):
            walk(n)
            if self.problems:
                return

    # ---------------------------------------------------------------- 代码
    def _names(self):
        """代码里的线和块叫什么。引脚名照写的来；内部的撞上了自己让开，不撞的一字不变"""
        pins = {self.clk, self.rst, *self.pins_in, *(p["name"] for p in self.pins_out)}
        taken, self.nets, self.insts = pins | set(self.blocks), {}, {}

        def free(name):
            while name in taken:
                name += "_n"
            taken.add(name)
            return name

        self.rst_wire = free("rst_in")
        for s in self.width:
            if "." in s:
                self.nets[s] = free(s.replace(".", "_", 1))
        for k in self.blocks:
            self.insts[k] = free("u_" + k) if k in pins else k

    def _net(self, src):
        return self.nets.get(src, src)

    def _expr(self, wires):
        parts = []
        for w in reversed(wires):
            if w.src is None:
                parts.append("{}'d{}".format(w.width, w.value))
                continue
            t = self._net(w.src)
            if (w.lo, w.width) != (0, self.width[w.src]):
                t += "[{}]".format(w.lo) if w.width == 1 else "[{}:{}]".format(w.lo + w.width - 1, w.lo)
            parts.append(("~" if w.invert else "") + t)
        return parts[0] if len(parts) == 1 else "{" + ", ".join(parts) + "}"

    def module(self, k):
        return "{}_{}".format(self.d["code"]["top"], k)

    def verilog(self):
        d, top = self.d, self.d["code"]["top"]
        names = {top, *self.blocks, *(p["name"] for p in d["spec"]["pins"])}
        if names & WORDS:
            raise D.DesignError(["{} 是 Verilog 的保留字，不能当名字，换一个".format("、".join(sorted(names & WORDS)))])
        self._names()
        t = ["// {} {}  {}".format(d["title"]["zh"], d["title"]["en"], d["rev"]),
             "// {} {}".format(d["notice"]["zh"], d["notice"]["en"]),
             "// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit",
             "`default_nettype none", "", "module {} (".format(top)]  # fmt: skip
        pins = d["spec"]["pins"]
        for n, p in enumerate(pins):
            t.append("    {} wire {}{}  // {} {}".format("input " if p["dir"] == "in" else "output", p["name"],
                                                         "," if n < len(pins) - 1 else "", p["zh"], p["en"]))  # fmt: skip
        t.append(");")
        rst = self.rst if self.rst_low else "~" + self.rst
        t.append("    wire {} = {};  // 复位，低有效 reset, active low".format(self.rst_wire, rst))
        maker = [k for k, b in self.blocks.items() if b.TYPE == RESET_BLOCK]
        for k, b in self.blocks.items():
            for p in b.outputs():
                t.append("    wire {}{};".format(rng(p.width), self._net(k + "." + p.name)))
        for k, b in self.blocks.items():
            own = self.rst_wire if not maker or k in maker else self._net(maker[0] + ".rst_out")
            ports = [("clk", self.clk), ("rst_n", own)]
            ports += [(p.name, self._expr(self.conn[k, p.name])) for p in b.inputs()]
            ports += [(p.name, self._net(k + "." + p.name)) for p in b.outputs()]
            t.append("\n    // {} {}".format(*b.TITLE))
            t.append("    {} {} (\n{}\n    );".format(self.module(k), self.insts[k], ",\n".join("        .{}({})".format(*x) for x in ports)))
        t.append("")
        for n, w in self.outs.items():
            t.append("    assign {} = {};".format(n, self._expr(w)))
        t.append("endmodule\n")
        return "\n".join(t) + "\n" + "\n".join(b.verilog(self.module(k)) for k, b in self.blocks.items()) + "\n`default_nettype wire\n"

    # ---------------------------------------------------------------- 参考模型
    def _value(self, wires, now):
        v = at = 0
        for w in wires:
            x = w.value if w.src is None else now[w.src] >> w.lo & ones(w.width)
            if w.invert:
                x ^= ones(w.width)
            v |= x << at
            at += w.width
        return v

    def run(self, words, watch=()):
        """逐拍跑。words：每拍 {引脚: 值}。→ 每拍的输出引脚，外加 watch 里点名的内部信号（块名.端口）"""
        m = Machine(self)
        res = []
        for w in words:
            o = m.tick(w)
            if watch:
                o.update({n: m.now[n] for n in watch})
            res.append(o)
        return res


class Machine:
    """参考模型，一拍一拍走：给这一拍的输入引脚，拿时钟沿之前的输出。下一拍的输入可以看着上一拍的输出定（I²C、编码器要这样）"""

    def __init__(self, chip):
        self.c = chip
        self.state = {k: b.reset() for k, b in chip.blocks.items()}
        self.maker = next((k for k, b in chip.blocks.items() if b.TYPE == RESET_BLOCK), None)
        self.now = dict.fromkeys(chip.width, 0)
        self.order = [(k, b, [(p.name, chip.conn[k, p.name]) for p in b.inputs()]) for k, b in chip.blocks.items()]

    def _look(self, wires):
        w = wires[0]
        if len(wires) == 1 and w.src is not None and not w.invert and not w.lo and w.width == self.c.width[w.src]:
            return self.now[w.src]  # 最常见的一种，走近路
        return self.c._value(wires, self.now)

    def tick(self, w):
        c, now, state = self.c, self.now, self.state
        alive = bool(w[c.rst]) == c.rst_low
        for n in c.pins_in:
            now[n] = w[n]
        if not alive:
            state = {k: b.reset() for k, b in c.blocks.items()}
        elif self.maker and not state[self.maker]["go"] >> (c.blocks[self.maker].p["stages"] - 1):
            state = {k: s if k == self.maker else c.blocks[k].reset() for k, s in state.items()}
        seen = {}
        for _ in range(len(self.order) + 2):  # 没有圈，来回几遍必定停下；第二遍起只重算输入变了的块
            moved = False
            for k, b, ins in self.order:
                got = {n: self._look(x) for n, x in ins}
                if seen.get(k) != got:
                    seen[k], moved = got, True
                    for n, v in b.out(state[k], got).items():
                        now[k + "." + n] = v
            if not moved:
                break
        else:
            raise RuntimeError("参考模型停不下来")
        outs = {n: self._look(x) for n, x in c.outs.items()}
        if alive:
            go = not self.maker or now[self.maker + ".rst_out"]
            state = {k: b.next(state[k], seen[k]) if go or k == self.maker else state[k] for k, b, _ in self.order}
        self.state = state
        return outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    try:
        d = D.load(a.root)
        text = Chip(d).verilog()
    except D.DesignError as e:
        print("\n".join(e.problems))
        return 3
    path = os.path.join(a.root, d["code"]["files"][0])
    if a.check:
        with open(path, encoding="utf-8") as f:
            same = f.read() == text
        print("一致" if same else "代码不是由 design.yaml 生成的那份，重新生成")
        return 0 if same else 1
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("写好", path)
    for u in Chip(d).unused:
        print("没用到的输出：", u)
    return 0


if __name__ == "__main__":
    sys.exit(main())
