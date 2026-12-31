# -*- coding: utf-8 -*-
"""接法检查：连得上不等于接得对。纯函数，不读文件、不调工具；规矩（guide）从外面传进来。

查四样：外面的引脚有没有先同步；该接出去的有没有接；几块之间固定的搭配；寄存器有没有白放。"""


def _src(chip, block, port):
    return [w.src for w in chip.conn[block, port]]


def run(chip, guide):
    """→ [说明]。空的就是没毛病"""
    out, rules = [], guide["blocks"]
    of = {}
    for k, b in chip.blocks.items():
        of.setdefault(b.TYPE, []).append(k)
    for (k, p), wires in chip.conn.items():
        rule = rules[chip.blocks[k].TYPE]
        raw = sorted({w.src for w in wires if w.src is not None and "." not in w.src})
        if raw and p not in rule.get("async", ()):
            out.append("块 {} 的端口 {} 直接接了外面的引脚 {}：外面的信号要先过 sync_filter".format(k, p, "、".join(raw)))
    loose = set(chip.unused)
    for k, b in chip.blocks.items():
        for p in rules[b.TYPE].get("need", ()):
            if k + "." + p in loose:
                out.append("块 {} 的输出 {} 没接到任何地方，这一块就白放了".format(k, p))
        if b.TYPE == "regfile":
            for f in b.fields:
                dead = {"rw": f.name, "pulse": f.name, "load": f.name + "_we"}.get(f.access)
                if dead and k + "." + dead in loose:
                    out.append("寄存器字段 {} 写了也没用：它的输出没接到任何块".format(f.name))
                if f.access == "load" and dead and k + "." + dead not in loose and k + "." + f.name + "_wd" in loose:
                    out.append("寄存器字段 {}：装入脉冲接了，装入数据 {}_wd 没接".format(f.name, f.name))
        if b.TYPE == "quad_decode":
            a, z, ok = _src(chip, k, "a") + _src(chip, k, "b"), _src(chip, k, "z"), _src(chip, k, "settled")
            flt = {x.split(".")[0] for x in a + z if x}
            if ok != [f + ".settled" for f in sorted(flt)] or any(chip.blocks[f].TYPE != "sync_filter" for f in flt if f in chip.blocks):
                out.append("块 {}：a、b、z 要来自同一个 sync_filter，settled 接它的 settled".format(k))
        if b.TYPE in ("spi_slave", "i2c_slave"):
            for r in of.get("regfile", ()):
                pairs = [(k, "rdata", r + ".rdata"), (r, "raddr", k + ".raddr"), (r, "we", k + ".we"),
                         (r, "waddr", k + ".waddr"), (r, "wdata", k + ".wdata")]  # fmt: skip
                for a, p, want in pairs:
                    if _src(chip, a, p) != [want]:
                        out.append("块 {} 的端口 {} 要接 {}".format(a, p, want))
        if b.TYPE == "pwm_center":
            locks = of.get("fault_lock", ())
            if locks:
                if not any(_src(chip, k, "kill") == [x + ".tripped"] for x in locks):
                    out.append("块 {} 的 kill 要接 fault_lock 的 tripped：故障时要在源头就停".format(k))
                direct = [n for n, w in chip.outs.items() if any(x.src in (k + ".hi", k + ".lo") for x in w)]
                if direct:
                    out.append("引脚 {} 直接来自 {}，绕过了故障封锁：要从 fault_lock 的 q 来".format("、".join(direct), k))
            for n, w in chip.outs.items():
                if any(x.invert and x.src and x.src.split(".")[0] in [k, *locks] and x.src.endswith((".hi", ".lo", ".q")) for x in w):
                    out.append("引脚 {} 把功率管信号取了反：复位和故障时会变成导通".format(n))
    if len(of.get("spi_slave", ())) + len(of.get("i2c_slave", ())) > 1 and "regfile" in of:
        out.append("一个寄存器表只能由一个主控接口来读写")
    if "clk_reset" not in of:
        out.append("少了 clk_reset：外面的复位要先过它，跟着时钟一起放开")
    return out
