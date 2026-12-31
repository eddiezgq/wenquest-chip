# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class Capture(Block):
    TYPE, GROUP = "capture", "encoder"
    TITLE = ("捕获与测频", "Period capture")
    ABOUT = (
        "量两个上升沿之间隔了几拍。隔得太久、计时器装不下，就报 late，不给数；所以给出来的周期一定是对的。脉冲停了不会马上报：要等下一个沿来了才知道，在那以前 period 一直是旧值。频率 = 时钟频率 ÷ 周期。",
        "Measures the clocks between two rising edges. If the gap is too long for the timer it reports late and gives no number, so a "
        "period that is given is always right. When the pulses stop nothing is reported until the next edge arrives; period keeps its old value. Frequency = clock frequency / period.",
    )
    PARAMS = {"bits": Param(24, 4, 32, zh="计时器位数", en="Timer width")}
    SETS = ({"bits": 4}, {"bits": 24}, {"bits": 32})
    PROPS = {
        "p_true": ("给出来的周期和从外面数的一样", "A period that is given equals the gap counted from outside"),
        "p_late": ("装不下的绝不给数，必报 late", "A gap too long for the timer never gives a number and always reports late"),
        "p_every": ("第二个沿起，每个沿都有交代", "From the second edge on, every edge gets an answer"),
        "p_keep": ("没有新结果时，旧结果不变", "The old result stays until a new one comes"),
        "p_count": ("内部计时和从外面数的一样", "The internal timer agrees with the outside count"),
        "c_valid": ("能给出周期", "Can give a period"),
    }
    DEPTH = 3

    def ports(self):
        n = self.p["bits"]
        return [
            inp("sig", 1, "要量的信号，已滤波", "Signal to measure, filtered"),
            inp("en", 1, "使能", "Enable"),
            out("period", n, "周期，几拍", "Period in clocks"),
            out("valid", 1, "有新结果，出一拍", "New result, one clock"),
            out("late", 1, "隔得太久，出一拍", "Gap too long, one clock"),
        ]

    def body(self):
        n = self.p["bits"]
        return """
    reg was, armed, valid_r, late_r;       // 上一拍；已经见过一个沿
    reg [{m}:0] timer, period_r;
    wire rise = en & sig & ~was;
    wire full = &timer;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            was <= 1'b1; armed <= 1'b0; valid_r <= 1'b0; late_r <= 1'b0; timer <= {n}'d0; period_r <= {n}'d0;
        end else begin
            was <= sig;
            valid_r <= rise & armed & ~full;
            late_r <= rise & armed & full;
            if (!en) begin armed <= 1'b0; timer <= {n}'d0; end
            else if (rise) begin
                armed <= 1'b1; timer <= {n}'d1;
                if (armed && !full) period_r <= timer;
            end else if (armed && !full) timer <= timer + {n}'d1;
        end
    assign period = period_r;
    assign valid = valid_r;
    assign late = late_r;""".format(n=n, m=n - 1)

    def formal_regs(self):
        return """    reg [{n}:0] f_gap;    // 从外面数：离上个上升沿几拍，多留一位，数到头停住
    reg f_seen;             // 使能以来见过上升沿
    wire f_rise = en && sig && !$past(sig);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_gap <= 0; f_seen <= 1'b0; end
        else if (!en) begin f_gap <= 0; f_seen <= 1'b0; end
        else if (rise) begin f_gap <= 1; f_seen <= 1'b1; end
        else if (f_seen && !(&f_gap)) f_gap <= f_gap + 1;""".format(n=self.p["bits"]).replace("    wire f_rise = en && sig && !$past(sig);\n", "")

    def formal(self):
        n = self.p["bits"]
        return """        if (f_ok) begin
            p_true: assert (!valid || (period == $past(f_gap) && $past(f_gap) < {top}));
            p_late: assert (!($past(rise) && $past(f_seen) && $past(f_gap) >= {top}) || (late && !valid));
            p_every: assert ((valid || late) == ($past(rise) && $past(f_seen)) && !(valid && late));
            p_keep: assert (valid || period == $past(period));
            c_valid: cover (valid && period > 2);
        end
        if (rst_n) p_count: assert (armed == f_seen && (f_gap >= {top} ? full : {{1'b0, timer}} == f_gap));""".format(top="{}'d{}".format(n + 1, ones(n)))

    def reset(self):
        return {"was": 1, "armed": 0, "valid": 0, "late": 0, "timer": 0, "period": 0}

    def out(self, s, i):
        return {"period": s["period"], "valid": s["valid"], "late": s["late"]}

    def next(self, s, i):
        rise, full = i["en"] and i["sig"] and not s["was"], s["timer"] == ones(self.p["bits"])
        t = dict(s, was=i["sig"], valid=int(rise and s["armed"] and not full), late=int(rise and s["armed"] and full))
        if not i["en"]:
            t["armed"] = t["timer"] = 0
        elif rise:
            t["armed"], t["timer"] = 1, 1
            if s["armed"] and not full:
                t["period"] = s["timer"]
        elif s["armed"] and not full:
            t["timer"] = s["timer"] + 1
        return t

    def stimulus(self, r, n):
        sig, left, en = 0, 3, 1
        for _ in range(n):
            left -= 1
            if left < 0:
                sig, left = sig ^ 1, r.choice([0, 1, 2, 5, 9, 20, r.randint(0, 40), r.choice([0, 300])])
            if r.random() < (0.005 if en else 0.2):
                en ^= 1
            yield {"sig": sig, "en": en}
