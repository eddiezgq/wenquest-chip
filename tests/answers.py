# -*- coding: utf-8 -*-
"""手写的标准答案：三条老需求和考卷第 1–6 题各一份。证明考题用现有的块做得出来、功能用例判得准，也给替身模型用。
这里的东西不进提示词，考试时模型看不到。"""

import copy
import os

import yaml

EXAM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exam")


def paper(name):
    with open(os.path.join(EXAM, name + ".yaml"), encoding="utf-8") as f:
        return {c["n"]: c for c in yaml.safe_load(f)["cases"]}


def pin(name, zh, src=None):
    p = {"name": name, "dir": "out" if src else "in", "zh": zh, "en": name}
    return dict(p, **{"from": src}) if src else p


def reg(addr, name, access, reset, *fields):
    return {"addr": addr, "name": name, "access": access, "reset": reset,
            "fields": [dict({"bits": b, "name": n, "zh": n, "en": n}, **({"access": a[0]} if a else {})) for b, n, *a in fields]}  # fmt: skip


def block(id_, type_, params=None, **ports):
    return {"id": id_, "type": type_, "params": params or {}, "ports": ports}


def host(kind, bits, **p):
    """主控接口 → (引脚, 块, regfile 的公共端口)"""
    if kind == "spi":
        pins = [pin("sclk", "SPI 时钟"), pin("cs_n", "片选，低有效"), pin("mosi", "数据进"), pin("miso", "数据出", "bus.miso")]
        b = block("bus", "spi_slave", dict(p, data_bits=bits), sclk="sclk", cs_n="cs_n", mosi="mosi", rdata="regs.rdata")
    else:
        pins = [pin("scl", "I2C 时钟"), pin("sda", "I2C 数据"), pin("sda_low", "拉低数据线", "bus.sda_low")]
        b = block("bus", "i2c_slave", dict(p, data_bits=bits), scl="scl", sda="sda", rdata="regs.rdata")
    return pins, b, {n: "bus." + n for n in ("raddr", "we", "waddr", "wdata")}


def make(name, pins, registers, blocks, sources, demands, demo, **more):
    return dict({"name": name, "title": {"zh": name, "en": name}, "purpose": {"zh": name, "en": name}, "pins": pins, "registers": registers,
                 "blocks": blocks, "sources": [dict(zip(("at", "quote", "how"), s, strict=False)) for s in sources],
                 "demands": [{"quote": q, "where": w} for q, w in demands], "demo": demo}, **more)  # fmt: skip


def wr(r, v):
    return {"op": "write", "reg": r, "value": v}


def rd(r, v):
    return {"op": "read", "reg": r, "expect": v}


def wait(n):
    return {"op": "wait", "clocks": n}


RST = block("rst", "clk_reset", {"div": 1})


def a1():
    pins, bus, r = host("spi", 32, mode=0)
    regs = [reg(0, "COUNT", "rw", 0, ("15:0", "n")), reg(1, "CTRL", "rw", 0, ("0", "dir"), ("1", "start", "pulse")),
            reg(2, "HIGH", "rw", 250, ("15:0", "t")), reg(3, "LOW", "rw", 250, ("15:0", "t")),
            reg(4, "IRQ", "w1c", 0, ("0", "done"))]  # fmt: skip
    return make("stepper", [*pins, pin("step", "脉冲", "mot.step"), pin("dir", "方向", "mot.dir"), pin("irq", "中断", "regs.irq_done_q")], regs,
                [RST, bus, block("mot", "step_pulse", {"count_bits": 16, "time_bits": 16}, start="regs.ctrl_start", stop=0, dir_in="regs.ctrl_dir",
                                 count="regs.count_n", setup=250, high="regs.high_t", low="regs.low_t"),
                 block("regs", "regfile", {"data_bits": 32}, **r, irq_done="mot.done")],
                [("clock", "50 MHz")],
                [("单轴步进控制芯片", "mot step dir"), ("50 MHz", "clk"), ("SPI 设脉冲个数", "bus COUNT"), ("方向", "CTRL"), ("高低电平时间", "HIGH LOW"),
                 ("发完给中断", "irq")],
                [wr("COUNT", 3), wr("HIGH", 40), wr("LOW", 40), wr("CTRL", 1), wr("CTRL", 3), wait(1000), {"op": "expect_pulses", "pin": "step", "count": 3},
                 {"op": "expect_pins", "pins": {"irq": 1, "dir": 1}}, wr("IRQ", 1), {"op": "expect_pins", "pins": {"irq": 0}}])  # fmt: skip


def a2():
    pins, bus, r = host("i2c", 32, address=0x40)
    pins += [pin(n, n) for n in ("a1", "b1", "a2", "b2")]
    regs = [reg(0, "POS1", "ro", 0, ("23:0", "v")), reg(1, "POS2", "ro", 0, ("23:0", "v")), reg(2, "CTRL", "pulse", 0, ("0", "clr1"), ("1", "clr2"))]
    blocks = [RST, bus, block("flt", "sync_filter", {"ways": 4, "len_bits": 4}, d=["a1", "b1", "a2", "b2"], len=5)]
    for i in (1, 2):
        blocks += [block("dec%d" % i, "quad_decode", {"times": 4}, a="flt.q[%d]" % (2 * i - 2), b="flt.q[%d]" % (2 * i - 1), z=0, settled="flt.settled",
                         en=1, inv=0, clear_on_index=0),
                   block("cnt%d" % i, "counter", {"bits": 24}, step="dec%d.step" % i, up="dec%d.up" % i, clear="regs.ctrl_clr%d" % i, load=0, din=0, mark=0)]  # fmt: skip
    blocks.append(block("regs", "regfile", {"data_bits": 32}, **r, pos1_v="cnt1.q", pos2_v="cnt2.q"))
    return make("dual_quad", pins, regs, blocks,
                [("bus.address", "I²C 地址 0x40"), ("dec1.times", "4 倍频"), ("dec2.times", "4 倍频"), ("cnt1.bits", "24 位"), ("cnt2.bits", "24 位")],
                [("两路正交编码器计数", "a1 b1 a2 b2"), ("4 倍频", "dec1 dec2"), ("各 24 位", "cnt1 cnt2"), ("I²C 地址 0x40 读数", "bus POS1 POS2"), ("能清零", "CTRL")],
                [{"op": "turn", "a": "a1", "b": "b1", "edges": 9, "clocks": 40}, rd("POS1", 9), rd("POS2", 0), wr("CTRL", 1), rd("POS1", 0)])  # fmt: skip


def _pwm(name, pairs, bits, mode, fault, extra, sources, demands):
    pins, bus, r = host("spi", 16, mode=mode)
    n = 2 * pairs
    out = [pin("{}{}".format(x, "abc"[i]), x, "lock.q[%d]" % (i * 2 + k)) for i in range(pairs) for k, x in enumerate(("h", "l"))]
    order = ["pwm.%s[%d]" % (x, i) for i in range(pairs) for x in ("hi", "lo")]
    regs = [reg(0, "CTRL", "rw", 0, ("0", "en"), ("1", "clear", "pulse")), reg(1, "DEAD", "rw", 50, ("7:0", "t")), reg(2, "STATE", "ro", 0, ("0", "locked"))]
    regs += [reg(4 + i, "DUTY%d" % i, "rw", 0, ("%d:0" % (bits - 1), "d")) for i in range(pairs)]
    more = {"state_locked": "lock.tripped"}
    if extra:
        regs.append(reg(9, "IRQ", "w1c", 0, ("0", "fault")))
        out.append(pin("irq", "中断", "regs.irq_fault_q"))
        more["irq_fault"] = "lock.tripped"
    return make(name, [*pins, pin("fault", "故障"), *out], regs,
                [RST, bus, block("pwm", "pwm_center", {"pairs": pairs, "bits": bits}, en="regs.ctrl_en", kill="lock.tripped", top=(1 << bits) - 1,
                                 dead="regs.dead_t", duty=["regs.duty%d_d" % i for i in range(pairs)]),
                 block("lock", "fault_lock", {"ways": 1, "len_bits": 4, "outs": n}, fault=fault, len=5, clear="regs.ctrl_clear", d=order),
                 block("regs", "regfile", {"data_bits": 16}, **r, **more)], sources, demands,
                [wr("DUTY0", 60), wr("CTRL", 1), wait(3000), {"op": "set", "pins": {"fault": int(fault[0] != "!")}}, wait(50), rd("STATE", 1),
                 {"op": "expect_pins", "pins": {"ha": 0, "la": 0}}, {"op": "set", "pins": {"fault": int(fault[0] == "!")}}, wait(50), wr("CTRL", 3),
                 rd("STATE", 0)])  # fmt: skip


def a3():
    return _pwm("half_bridge", 1, 8, 3, "fault", False, [("bus.mode", "SPI 模式 3"), ("pwm.bits", "8 位分辨率")],
                [("单相半桥 PWM", "pwm ha la"), ("SPI 模式 3", "bus"), ("8 位分辨率", "DUTY0"), ("死区可设", "DEAD"), ("一路故障输入", "fault lock"), ("故障后要主控清除", "CTRL")])  # fmt: skip


def b0():
    return _pwm("three_phase", 3, 10, 0, "!fault", True, [("bus.mode", "SPI 模式 0"), ("pwm.bits", "10 位分辨率")],
                [("三相互补 PWM", "pwm"), ("10 位分辨率", "DUTY0"), ("死区可设", "DEAD"), ("驱动器故障信号低有效", "fault"), ("一来就封锁", "lock"),
                 ("主控清除才恢复", "CTRL"), ("SPI 模式 0", "bus"), ("故障时给中断", "irq")])  # fmt: skip


def a4():
    return make("two_periods", [pin("p1", "脉冲 1"), pin("p2", "脉冲 2"), pin("tx", "串口", "ser.tx")], [],
                [block("rst", "clk_reset", {"div": 500000}), block("flt", "sync_filter", {"ways": 2, "len_bits": 4}, d=["p1", "p2"], len=5),
                 block("cap1", "capture", {"bits": 24}, sig="flt.q[0]", en=1), block("cap2", "capture", {"bits": 24}, sig="flt.q[1]", en=1),
                 block("pack", "byte_send", {"bytes": 6}, load="rst.tick", word=["cap2.period", "cap1.period"], full="ser.tx_full"),
                 block("ser", "uart", {"parity": "even", "depth": 2, "div_bits": 10}, div=434, rx=1, tx_data="pack.data", tx_we="pack.we", rx_re=0)],
                [("clock", "时钟 50 MHz"), ("rst.div", "每 10 毫秒", "clk*10e-3"), ("cap1.bits", "24 位"), ("cap2.bits", "24 位"),
                 ("ser.div", "115200", "clk/115200"), ("ser.parity", "偶校验")],
                [("量两路脉冲的周期", "cap1 cap2 p1 p2"), ("24 位", "cap1 cap2"), ("每 10 毫秒从串口发一次", "rst tx"), ("115200", "ser"), ("偶校验", "ser"),
                 ("时钟 50 MHz", "clk")],
                [{"op": "pulses", "pin": "p1", "count": 4, "high": 300, "low": 300}, {"op": "pulses", "pin": "p2", "count": 4, "high": 100, "low": 100},
                 wait(540000), {"op": "expect_bytes", "block": "ser", "bytes": [0, 2, 0x58, 0, 0, 200]}])  # fmt: skip


def a5():
    pins, bus, r = host("i2c", 32, address=0x22)
    return make("ssi_bridge", [*pins, pin("data", "编码器数据"), pin("sck", "编码器时钟", "ssi.sck")], [reg(0, "ANGLE", "ro", 0, ("23:0", "v"))],
                [RST, bus, block("ssi", "ssi_master", {"bits": 24, "code": "binary", "time_bits": 12}, start=1, sdi="data", half=50, gap=1250),
                 block("regs", "regfile", {"data_bits": 32}, **r, angle_v="ssi.q")],
                [("bus.address", "地址 0x22"), ("ssi.bits", "24 位"), ("ssi.code", "二进制"), ("ssi.half", "500 kHz", "clk/2/500e3")],
                [("读 24 位二进制 SSI 编码器", "ssi"), ("时钟 500 kHz", "sck"), ("主控用 I²C 随时读最新值", "bus ANGLE"), ("地址 0x22", "bus")],
                [{"op": "encoder", "block": "ssi", "value": 123456}, wait(9000), rd("ANGLE", 123456)])  # fmt: skip


def _enc(name, mode, bits, end, times, z, quotes):
    pins, bus, r = host("spi", 32, mode=mode)
    ins = ["a", "b", *(["z"] if z else [])]
    return make(name, [*pins, *[pin(n, n) for n in ins], pin("irq", "丢步中断", "regs.irq_lost_q")],
                [reg(0, "COUNT", "ro", 0, ("%d:0" % (bits - 1), "v")), reg(1, "IRQ", "w1c", 0, ("0", "lost")), *([reg(2, "CTRL", "rw", 0, ("0", "zclr"))] if z else [])],
                [RST, bus, block("flt", "sync_filter", {"ways": len(ins), "len_bits": 4}, d=ins, len=5),
                 block("dec", "quad_decode", {"times": times}, a="flt.q[0]", b="flt.q[1]", z="flt.q[2]" if z else 0, settled="flt.settled", en=1, inv=0,
                       clear_on_index="regs.ctrl_zclr" if z else 0),
                 block("cnt", "counter", {"bits": bits, "at_end": end}, step="dec.step", up="dec.up", clear="dec.clear" if z else 0, load=0, din=0, mark=0),
                 block("regs", "regfile", {"data_bits": 32}, **r, count_v="cnt.q", irq_lost="dec.lost")],
                [("bus.mode", quotes[0]), ("dec.times", quotes[1]), ("cnt.bits", quotes[2]), *([("cnt.at_end", quotes[3])] if end == "stop" else [])],
                quotes[4], [{"op": "turn", "a": "a", "b": "b", "edges": 4 * 5, "clocks": 40}, rd("COUNT", 5 * times), rd("IRQ", 0)])  # fmt: skip


def a6():
    return _enc("quad_x2", 0, 16, "stop", 2, False, ("SPI mode 0", "x2 decoding", "16-bit count", "stops at the ends", [
        ("Quadrature counter chip: x2 decoding", "dec"), ("16-bit count that stops at the ends", "cnt"), ("SPI mode 0", "bus"), ("interrupt on a lost step", "irq")]))  # fmt: skip


def a0():
    return _enc("quad_z", 0, 32, "wrap", 4, True, ("SPI 模式 0", "4 倍频", "32 位计数", None, [
        ("读一个带 Z 相的正交编码器", "a b z"), ("4 倍频", "dec"), ("32 位计数", "cnt COUNT"), ("Z 相可以清零", "CTRL"), ("主控用 SPI 模式 0 读写", "bus"),
        ("丢步时给中断", "irq")]))  # fmt: skip


def c0():
    return make("sensor", [pin("data", "编码器数据"), pin("sck", "编码器时钟", "ssi.sck"), pin("speed", "转速脉冲"), pin("tx", "串口", "ser.tx")], [],
                [block("rst", "clk_reset", {"div": 5000}), block("ssi", "ssi_master", {"bits": 16, "code": "gray", "time_bits": 12}, start="rst.tick", sdi="data", half=25, gap=1250),
                 block("flt", "sync_filter", {"ways": 1, "len_bits": 4}, d="speed", len=5), block("cap", "capture", {"bits": 24}, sig="flt.q", en=1),
                 block("pack", "byte_send", {"bytes": 5}, load="ssi.valid", word=["cap.period", "ssi.q"], full="ser.tx_full"),
                 block("ser", "uart", {"parity": "none", "depth": 2, "div_bits": 6}, div=50, rx=1, tx_data="pack.data", tx_we="pack.we", rx_re=0)],
                [("rst.div", "每秒 1 万次", "clk/1e4"), ("ssi.bits", "16 位"), ("ssi.code", "格雷码"), ("ssi.half", "时钟 1 MHz", "clk/2/1e6"), ("cap.bits", "24 位"),
                 ("ser.div", "1 Mbit/s", "clk/1e6"), ("ser.parity", "无校验")],
                [("每秒 1 万次读 16 位格雷码 SSI 编码器", "rst ssi"), ("编码器时钟 1 MHz", "sck"), ("同时量一路转速脉冲的周期", "cap speed"), ("24 位", "cap"),
                 ("一起从串口发出去", "pack tx"), ("1 Mbit/s", "ser"), ("无校验", "ser")],
                [{"op": "encoder", "block": "ssi", "value": 0x1234}, {"op": "pulses", "pin": "speed", "count": 30, "high": 200, "low": 200}, wait(4000),
                 {"op": "expect_bytes", "block": "ser", "bytes": [0x12, 0x34, 0, 1, 0x90]}])  # fmt: skip


GOOD = {"A": a0, "B": b0, "C": c0, 1: a1, 2: a2, 3: a3, 4: a4, 5: a5, 6: a6}


def good(n):
    """→ (需求, 单子)"""
    return {**paper("paper0"), **paper("paper1")}[n]["requirement"], copy.deepcopy(GOOD[n]())


class Stub:
    """替身模型：按次序交准备好的单子；验收员默认每条都说做到了"""

    def __init__(self, *answers, reviews=None):
        self.answers, self.reviews, self.seen = list(answers), reviews, []

    def design(self, requirement, cat, feedback):
        self.seen.append(feedback)
        return self.answers[min(len(self.seen), len(self.answers)) - 1]

    def review(self, requirement, facts):
        if self.reviews is not None:
            return self.reviews.pop(0) if self.reviews else None
        return {"rows": [{"quote": requirement, "met": "yes", "where": "", "why": "做到了"}], "purpose_ok": "yes"}

    def by(self):
        return "替身"
