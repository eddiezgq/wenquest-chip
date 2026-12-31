# -*- coding: utf-8 -*-
"""功能块的公共部分。每块五样：参数和端口、代码生成、参考模型、形式验证的性质、面积和速度估算（X2 细则 D1）。

参考模型的约定：每拍先由状态和输入算出输出（out），时钟沿到来时算出下一拍的状态（next）。
状态和端口都是非负整数。输出在时钟沿之前采样。"""

import random


class ParamError(ValueError):
    """参数超出范围。说清楚能到多少，不悄悄改成能用的值（X2 细则 D5）"""


class Param:
    def __init__(self, default, lo=None, hi=None, choices=None, zh="", en=""):
        self.default, self.lo, self.hi, self.choices, self.zh, self.en = default, lo, hi, choices, zh, en

    def check(self, where, v):
        if self.choices is not None:
            if type(v) is not type(self.default) or v not in self.choices:
                raise ParamError("{} 写成 {}，只能是 {}".format(where, v, "、".join(str(c) for c in self.choices)))
        elif isinstance(v, bool) or not isinstance(v, int) or not self.lo <= v <= self.hi:
            raise ParamError("{} 写成 {}，范围是 {}–{} 的整数".format(where, v, self.lo, self.hi))
        return v


class Port:
    """comb：这个输出当拍就跟着哪些输入变（用来查有没有绕成圈）"""

    def __init__(self, name, dir, width, zh, en, comb=()):
        self.name, self.dir, self.width, self.zh, self.en, self.comb = name, dir, width, zh, en, tuple(comb)


def inp(name, width, zh, en):
    return Port(name, "in", width, zh, en)


def out(name, width, zh, en, comb=()):
    return Port(name, "out", width, zh, en, comb)


def rng(width):
    return "[{}:0] ".format(width - 1) if width > 1 else ""


def ones(width):
    return (1 << width) - 1


class Block:
    TYPE = GROUP = ""
    TITLE = ("", "")
    ABOUT = ("", "")
    PARAMS = {}
    SETS = ()  # 三组参数：最小、常用、最大
    PROPS = {}  # 性质的名字 → （中文，英文）
    DEPTH = 4  # 归纳法看几拍
    COVER = 40  # 走到各种情形最多几拍
    RESETS = 150  # 随机激励里平均几拍复位一次
    EXCUSED = {}  # 自动改坏后查不出、又确实不影响功能的：{改动的说明: 为什么}

    def __init__(self, params=None, registers=None):
        params = dict(params or {})
        for k in params:
            if k not in self.PARAMS:
                raise ParamError("没有 {} 这个参数，能写的有：{}".format(k, "、".join(self.PARAMS) or "（无）"))
        self.p = {k: d.check(k, params.get(k, d.default)) for k, d in self.PARAMS.items()}
        self.registers = registers
        self.check()

    def check(self):
        """几个参数之间的关系"""

    def ports(self):
        raise NotImplementedError

    def body(self):
        raise NotImplementedError

    def formal(self):
        """always @(posedge clk) 里的性质。可以用 f_ok：这一拍和上一拍都没有复位"""
        raise NotImplementedError

    def formal_regs(self):
        """性质要用的观察寄存器"""
        return ""

    def guide(self):
        """只在确认“走得到”时用的引导：几条 assume，免得求解器在几十拍里瞎找"""
        return ""

    def reset(self):
        return {}

    def out(self, s, i):
        raise NotImplementedError

    def next(self, s, i):
        return s

    # ---------------------------------------------------------------- 共用
    def inputs(self):
        return [p for p in self.ports() if p.dir == "in"]

    def outputs(self):
        return [p for p in self.ports() if p.dir == "out"]

    def verilog(self, name, regs=True):
        """→ 整个模块。regs：输出是在模块里用 reg 声明，还是连线，由 body 自己声明，这里一律 wire"""
        rows = [("input ", 1, "clk", "时钟 clock"), ("input ", 1, "rst_n", "复位，低有效 reset, active low")]
        rows += [("input " if p.dir == "in" else "output", p.width, p.name, "{} {}".format(p.zh, p.en)) for p in self.ports()]
        lines = []
        for k, (d, w, n, note) in enumerate(rows):
            lines.append("    {} wire {:<8}{}{}  // {}".format(d, rng(w).strip(), n, "," if k < len(rows) - 1 else "", note))
        what = "、".join("{}={}".format(k, v) for k, v in self.p.items())
        text = "// {} {}{}\nmodule {} (\n{}\n);\n{}\n".format(self.TITLE[0], self.TITLE[1], "（{}）".format(what) if what else "",
                                                              name, "\n".join(lines), self.body().strip("\n"))  # fmt: skip
        guide = GUIDE.format(self.guide().strip("\n")) if self.guide() else ""
        parts = {"regs": self.formal_regs().strip("\n"), "props": self.formal().strip("\n"), "guide": guide}
        return text + FORMAL.format(**parts) + "endmodule\n"

    def stimulus(self, r, n):
        """随机激励：每拍一个 {端口: 值}。一位的信号大多不动，免得什么都走不到"""
        now = {p.name: 0 for p in self.inputs()}
        for _ in range(n):
            for p in self.inputs():
                if r.random() < 0.2:
                    now[p.name] = self.pick(r, p)
            yield dict(now)

    def pick(self, r, port):
        top = ones(port.width)
        return r.choice([0, 1, top, r.randint(0, top), min(top, r.randint(0, 5))])

    def random_run(self, seed, n):
        r = random.Random("{}/{}".format(self.TYPE, seed))
        words = []
        down = 2  # 还要复位几拍。开头必复位，以后平均每 RESETS 拍来一次：复位后的头几拍最容易藏错
        for i in self.stimulus(r, n):
            words.append(dict(i, rst_n=int(down == 0)))
            down = down - 1 if down else r.randint(1, 2) * (r.random() < 1 / self.RESETS)
        return words

    def model_run(self, words):
        """参考模型逐拍跑 → 每拍的输出"""
        s, res = self.reset(), []
        for w in words:
            if not w["rst_n"]:
                s = self.reset()
            res.append(self.out(s, w))
            if w["rst_n"]:
                s = self.next(s, w)
        return res


FORMAL = """`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
{regs}
    always @(posedge clk) begin
{props}
    end
{guide}`endif
"""
GUIDE = "`ifdef GUIDE\n{}\n`endif\n"
