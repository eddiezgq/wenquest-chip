# -*- coding: utf-8 -*-
import re

from .base import Block, Param, ParamError, inp, ones, out, rng


class Field:
    """寄存器表里的一段"""

    def __init__(self, reg, f, bits):
        m = re.fullmatch(r"(\d+)(?::(\d+))?", str(f["bits"]))
        self.hi, self.lo = int(m.group(1)), int(m.group(2) or m.group(1))
        self.width = self.hi - self.lo + 1
        self.access = f.get("access", reg["access"])
        self.keep = f.get("keep", "event")
        self.addr, self.zh, self.en = reg["addr"], f["zh"], f["en"]
        self.reset = reg["reset"] >> self.lo & ones(self.width)
        if "name" not in f and self.access != "const":
            raise ParamError("寄存器 {} 的第 {} 位要起个 name".format(reg["name"], f["bits"]))
        self.name = "{}_{}".format(reg["name"], f.get("name", "const")).lower()
        if self.hi >= bits:
            raise ParamError("寄存器 {} 的第 {} 位超出了 {} 位数据".format(reg["name"], f["bits"], bits))
        if self.access in ("ro", "load", "pulse") and self.reset:
            raise ParamError("{} 的值不在寄存器表里存着，这几位的复位值要写 0".format(self.name))


class Regfile(Block):
    TYPE, GROUP = "regfile", "common"
    TITLE = ("寄存器表", "Register table")
    ABOUT = (
        "由 design.yaml 的寄存器表生成。每个字段按自己的种类出端口：读写、只读、固定值、写 1 清除、装入、脉冲。没有的地址读回 0，写了不起作用。",
        "Generated from the register table in design.yaml. Each field gets ports by its kind: read-write, read-only, constant, "
        "write-1-to-clear, load or pulse. Unused addresses read 0 and ignore writes.",
    )
    PARAMS = {"data_bits": Param(32, choices=(8, 16, 32), zh="数据位数", en="Data width")}
    SETS = ({"data_bits": 8}, {"data_bits": 32}, {"data_bits": 16})
    DEPTH = 2

    # 没给寄存器表时用的样例：每种字段都有，库里证它
    SAMPLE = [
        {"addr": 0, "name": "ID", "access": "const", "reset": 0x5A, "fields": [{"bits": "7:0", "zh": "", "en": ""}]},
        {"addr": 1, "name": "CTRL", "access": "rw", "reset": 0x31, "fields": [
            {"bits": "0", "name": "en", "zh": "", "en": ""}, {"bits": "7:4", "name": "len", "zh": "", "en": ""}]},
        {"addr": 2, "name": "STAT", "access": "w1c", "reset": 0, "fields": [
            {"bits": "0", "name": "err", "zh": "", "en": ""}, {"bits": "1", "name": "old", "keep": "clear", "zh": "", "en": ""},
            {"bits": "3:2", "name": "live", "access": "ro", "zh": "", "en": ""}]},
        {"addr": 5, "name": "CNT", "access": "load", "reset": 0, "fields": [{"bits": "7:0", "name": "v", "zh": "", "en": ""}]},
        {"addr": 0x7F, "name": "CMD", "access": "pulse", "reset": 0, "fields": [
            {"bits": "0", "name": "go", "zh": "", "en": ""}, {"bits": "1", "name": "halt", "zh": "", "en": ""}]},
    ]  # fmt: skip

    def check(self):
        regs = self.SAMPLE if self.registers is None else self.registers
        self.fields = [Field(r, f, self.p["data_bits"]) for r in regs for f in r["fields"]]
        seen = set()
        for f in self.fields:
            if f.access != "const" and f.name in seen:
                raise ParamError("寄存器字段 {} 重名".format(f.name))
            seen.add(f.name)
        self.addrs = [r["addr"] for r in regs]

    @property
    def PROPS(self):
        t = {
            "p_none": ("没有的地址读回 0", "Unused addresses read 0"),
            "p_read": ("每个地址读回的就是它的字段", "Each address reads back its own fields"),
        }
        for f in self.fields:
            if f.access == "rw":
                t["p_" + f.name] = (f.name + "：只有写它这个地址才变，写什么是什么", f.name + ": only a write to its address changes it")
                t["c_" + f.name] = (f.name + "：改得动", f.name + ": can be changed")
            elif f.access == "w1c":
                why = ("事件不丢", "no event is lost") if f.keep == "event" else ("清除优先", "clearing wins")
                t["p_" + f.name] = (f.name + "：来事件置 1，写 1 才清，" + why[0], f.name + ": set by its event, cleared by writing 1, " + why[1])
            elif f.access in ("load", "pulse"):
                t["p_" + f.name] = (f.name + "：只有写它这个地址才出脉冲", f.name + ": pulses only on a write to its address")
        return t

    def ports(self):
        n = self.p["data_bits"]
        t = [
            inp("raddr", 7, "读哪个", "Register to read"),
            out("rdata", n, "它的值", "Its value", ["raddr"] + [f.name for f in self.fields if f.access in ("ro", "load")]),
            inp("we", 1, "写", "Write"),
            inp("waddr", 7, "写哪个", "Register to write"),
            inp("wdata", n, "写什么", "What to write"),
        ]
        wr = ("we", "waddr", "wdata")
        for f in self.fields:
            if f.access == "rw":
                t.append(out(f.name, f.width, f.zh, f.en))
            elif f.access == "ro":
                t.append(inp(f.name, f.width, f.zh, f.en))
            elif f.access == "w1c":
                t.append(inp(f.name, f.width, f.zh + "（事件）", f.en + " (event)"))
                t.append(out(f.name + "_q", f.width, f.zh, f.en))
            elif f.access == "load":
                t.append(inp(f.name, f.width, f.zh, f.en))
                t.append(out(f.name + "_we", 1, f.zh + "（装入脉冲）", f.en + " (load pulse)", ("we", "waddr")))
                t.append(out(f.name + "_wd", f.width, f.zh + "（装入数据）", f.en + " (load data)", ("wdata",)))
            elif f.access == "pulse":
                t.append(out(f.name, f.width, f.zh, f.en, wr))
        return t

    def _kept(self):
        return [f for f in self.fields if f.access in ("rw", "w1c")]

    @staticmethod
    def _part(f):
        return "wdata[{}:{}]".format(f.hi, f.lo) if f.width > 1 else "wdata[{}]".format(f.lo)

    def _word(self, addr, reg=lambda f: f.name + "_r"):
        """一个地址读出来是什么"""
        parts, top = [], self.p["data_bits"]
        for f in sorted((f for f in self.fields if f.addr == addr), key=lambda f: -f.hi):
            if top > f.hi + 1:
                parts.append("{}'d0".format(top - f.hi - 1))
            if f.access == "const":
                parts.append("{}'h{:X}".format(f.width, f.reset))
            elif f.access == "pulse":
                parts.append("{}'d0".format(f.width))
            else:
                parts.append(reg(f) if f.access in ("rw", "w1c") else f.name)
            top = f.lo
        if top:
            parts.append("{}'d0".format(top))
        return "{" + ", ".join(parts) + "}"

    def body(self):
        n = self.p["data_bits"]
        t = []
        for f in self._kept():
            t.append("    reg {}{}_r;".format(rng(f.width), f.name))
        t.append("    reg [{}:0] rd;".format(n - 1))
        t.append("    always @* case (raddr)")
        for a in self.addrs:
            t.append("        7'h{:02X}: rd = {};".format(a, self._word(a)))
        t.append("        default: rd = {}'d0;\n    endcase\n    assign rdata = rd;".format(n))
        if self._kept():
            t.append("    always @(posedge clk or negedge rst_n)\n        if (!rst_n) begin")
            for f in self._kept():
                t.append("            {}_r <= {}'h{:X};".format(f.name, f.width, f.reset))
            t.append("        end else begin")
            for f in self._kept():
                hit = "we && waddr == 7'h{:02X}".format(f.addr)
                if f.access == "rw":
                    t.append("            if ({}) {}_r <= {};".format(hit, f.name, self._part(f)))
                else:
                    gone = "(({}) ? {} : {}'d0)".format(hit, self._part(f), f.width)
                    form = "({n}_r & ~{g}) | {n}" if f.keep == "event" else "({n}_r | {n}) & ~{g}"
                    t.append("            {}_r <= {};".format(f.name, form.format(n=f.name, g=gone)))
            t.append("        end")
        for f in self.fields:
            hit = "we && waddr == 7'h{:02X}".format(f.addr)
            if f.access == "rw":
                t.append("    assign {n} = {n}_r;".format(n=f.name))
            elif f.access == "w1c":
                t.append("    assign {n}_q = {n}_r;".format(n=f.name))
            elif f.access == "load":
                t.append("    assign {n}_we = {h};\n    assign {n}_wd = {p};".format(n=f.name, h=hit, p=self._part(f)))
            elif f.access == "pulse":
                t.append("    assign {n} = ({h}) ? {p} : {w}'d0;".format(n=f.name, h=hit, p=self._part(f), w=f.width))
        return "\n".join(t)

    def formal(self):
        n = self.p["data_bits"]
        port = {"rw": "{}", "w1c": "{}_q"}
        t = ["        if (f_ok) begin"]
        for f in self.fields:
            hit = "$past(we && waddr == 7'd{})".format(f.addr)
            wd, name = "$past({})".format(self._part(f)), f.name
            if f.access == "rw":
                t.append("            p_{n}: assert ({n} == ({h} ? {w} : $past({n})));".format(n=name, h=hit, w=wd))
                t.append("            c_{n}: cover ({n} != $past({n}));".format(n=name))
            elif f.access == "w1c":
                gone = "({} ? {} : {}'d0)".format(hit, wd, f.width)
                want = "($past({n}_q) & ~{g}) | $past({n})" if f.keep == "event" else "($past({n}_q) | $past({n})) & ~{g}"
                t.append("            p_{n}: assert ({n}_q == ({w}));".format(n=name, w=want.format(n=name, g=gone)))
        t.append("        end\n        if (rst_n) begin")
        for f in self.fields:
            here = "(we && waddr == 7'd{})".format(f.addr)
            if f.access == "load":
                t.append("            p_{n}: assert ({n}_we == {h} && {n}_wd == {p});".format(n=f.name, h=here, p=self._part(f)))
            elif f.access == "pulse":
                t.append("            p_{n}: assert ({n} == ({h} ? {p} : {w}'d0));".format(n=f.name, h=here, p=self._part(f), w=f.width))
        reads = " && ".join("(raddr != 7'd{} || rdata == {})".format(a, self._word(a, lambda f: port[f.access].format(f.name)))
                            for a in self.addrs)  # fmt: skip
        known = " || ".join("raddr == 7'd{}".format(a) for a in self.addrs)
        t.append("            p_read: assert ({});".format(reads))
        t.append("            p_none: assert ({} || rdata == {}'d0);".format(known, n))
        t.append("        end")
        return "\n".join(t)

    def reset(self):
        return {f.name: f.reset for f in self._kept()}

    def out(self, s, i):
        o, rd = {}, 0
        for f in self.fields:
            hit = i["we"] and i["waddr"] == f.addr
            wd = i["wdata"] >> f.lo & ones(f.width)
            val = {"rw": s, "w1c": s, "ro": i, "load": i}.get(f.access, {f.name: f.reset if f.access == "const" else 0})[f.name]
            if i["raddr"] == f.addr:
                rd |= val << f.lo
            if f.access == "rw":
                o[f.name] = val
            elif f.access == "w1c":
                o[f.name + "_q"] = val
            elif f.access == "load":
                o[f.name + "_we"], o[f.name + "_wd"] = int(bool(hit)), wd
            elif f.access == "pulse":
                o[f.name] = wd if hit else 0
        return dict(o, rdata=rd)

    def next(self, s, i):
        t = dict(s)
        for f in self._kept():
            hit = i["we"] and i["waddr"] == f.addr
            wd = i["wdata"] >> f.lo & ones(f.width)
            if f.access == "rw":
                t[f.name] = wd if hit else s[f.name]
            else:
                gone = wd if hit else 0
                t[f.name] = (s[f.name] & ~gone) | i[f.name] if f.keep == "event" else (s[f.name] | i[f.name]) & ~gone
        return t

    def pick(self, r, port):
        if port.name in ("raddr", "waddr") and r.random() < 0.85:
            return r.choice(self.addrs)
        return super().pick(r, port)
