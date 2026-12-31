# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out, rng


class SyncFilter(Block):
    TYPE, GROUP = "sync_filter", "encoder"
    TITLE = ("同步与滤波", "Synchroniser and glitch filter")
    ABOUT = (
        "外面来的信号先过两级同步，再滤毛刺：和现在的输出不同，而且连续 len+1 拍都不同，输出才跟过去。",
        "Two synchroniser stages, then a glitch filter: the output follows only after len+1 clocks in a row that differ.",
    )
    PARAMS = {
        "ways": Param(1, 1, 8, zh="几路信号", en="Number of signals"),
        "len_bits": Param(4, 1, 8, zh="滤波长度的位数，8 位最长 256 拍", en="Bits of the filter length, 8 bits = up to 256 clocks"),
    }
    SETS = ({"ways": 1, "len_bits": 1}, {"ways": 3, "len_bits": 4}, {"ways": 8, "len_bits": 8})
    PROPS = {
        "p_sync": ("同步正好晚两拍", "The synchroniser is exactly two clocks late"),
        "p_short": ("短于设定的毛刺绝不通过", "A pulse shorter than the setting never gets through"),
        "p_follow": ("够长的变化一定跟过去", "A change that lasts long enough is followed"),
        "p_settled": ("稳定标志只在全部跟上时有效", "settled is high only when every output has caught up"),
        "c_rise": ("输出能升上去", "The output can rise"),
        "c_fall": ("升上去以后能降下来", "The output can fall again"),
    }
    DEPTH = 3

    def ports(self):
        n, b = self.p["ways"], self.p["len_bits"]
        return [
            inp("d", n, "外面来的信号", "Raw inputs"),
            inp("len", b, "滤波长度", "Filter length"),
            out("q", n, "滤波后的信号", "Filtered outputs"),
            out("settled", 1, "输出已和输入一致", "Outputs agree with the inputs"),
        ]

    def body(self):
        n, b = self.p["ways"], self.p["len_bits"]
        t = []
        for k in range(n):
            d = "d[{}]".format(k) if n > 1 else "d"
            t.append("""
    reg [1:0] s{k};  // 第 {k} 路：两级同步
    reg       q{k};  // 滤波后
    reg {r}c{k};  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s{k} <= 2'b00; q{k} <= 1'b0; c{k} <= {b}'d0; end
        else begin
            s{k} <= {{s{k}[0], {d}}};
            if (s{k}[1] == q{k}) c{k} <= {b}'d0;
            else if (c{k} >= len) begin q{k} <= s{k}[1]; c{k} <= {b}'d0; end
            else c{k} <= c{k} + {b}'d1;
        end""".format(k=k, d=d, r=rng(b), b=b))
        every = range(n - 1, -1, -1)
        t.append("    assign q = {{{}}};".format(", ".join("q%d" % k for k in every)))
        t.append("    assign settled = {};".format(" & ".join("(s{k}[1] == q{k})".format(k=k) for k in every)))
        return "\n".join(t)

    def formal_regs(self):
        return """    wire [{m}:0] f_s0 = {{{s0}}}, f_s1 = {{{s1}}};
    integer k;
    reg [8:0] f_run [0:{m}];  // 从外面数：同步后的信号和输出连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) for (k = 0; k <= {m}; k = k + 1) f_run[k] <= 9'd0;
        else for (k = 0; k <= {m}; k = k + 1)
            f_run[k] <= (f_s1[k] != q[k] && !(f_run[k] >= len)) ? f_run[k] + 9'd1 : 9'd0;""".format(
            m=self.p["ways"] - 1,
            s0=", ".join("s%d[0]" % k for k in range(self.p["ways"] - 1, -1, -1)),
            s1=", ".join("s%d[1]" % k for k in range(self.p["ways"] - 1, -1, -1)),
        ).replace("q[k]", "q[k]" if self.p["ways"] > 1 else "q")

    def formal(self):
        n = self.p["ways"]
        t = ["        if (f_ok) begin"]
        cmp_short, follow, run = [], [], []
        for k in range(n):
            t0 = {"k": k, "q": "q%d" % k}
            cmp_short.append("(q{k} == $past(q{k}) || ($past(f_run[{k}]) >= $past(len) && $past(f_s1[{k}]) != $past(q{k})))".format(**t0))
            follow.append("(!($past(f_s1[{k}]) != $past(q{k}) && $past(f_run[{k}]) >= $past(len)) || q{k} == $past(f_s1[{k}]))".format(**t0))
            run.append("f_run[{k}] == {{1'b0, c{k}}}".format(**t0) if self.p["len_bits"] == 8 else "f_run[{k}] == c{k}".format(**t0))
        t.append("            p_sync: assert (f_s0 == $past(d) && f_s1 == $past(f_s0));")
        t.append("            p_short: assert ({});".format("\n                && ".join(cmp_short)))
        t.append("            p_follow: assert ({});".format("\n                && ".join(follow)))
        t.append("            c_rise: cover (q0 && !$past(q0) && len != 0);")
        t.append("            c_fall: cover (!q0 && $past(q0) && len != 0);")
        t.append("        end")
        t.append("        if (rst_n) begin")
        t.append("            p_settled: assert (settled == (f_s1 == q));")
        t.append("            p_count: assert ({});".format(" && ".join(run)))
        t.append("        end")
        return "\n".join(t)

    PROPS["p_count"] = ("内部计数和从外面数的一样", "The internal count equals the count seen from outside")

    def reset(self):
        n = self.p["ways"]
        return {"s0": 0, "s1": 0, "q": 0, "c": (0,) * n}

    def out(self, s, i):
        return {"q": s["q"], "settled": int(s["s1"] == s["q"])}

    def next(self, s, i):
        q, c = s["q"], list(s["c"])
        for k in range(self.p["ways"]):
            if (s["s1"] >> k & 1) == (s["q"] >> k & 1):
                c[k] = 0
            elif c[k] >= i["len"]:
                q, c[k] = q ^ (1 << k), 0
            else:
                c[k] += 1
        return {"s0": i["d"], "s1": s["s0"], "q": q, "c": tuple(c)}

    def stimulus(self, r, n):
        """每路各自忽长忽短；长度偶尔才变，好让长滤波真的数到头"""
        now, hold = {"d": 0, "len": 1}, [0] * self.p["ways"]
        for _ in range(n):
            if r.random() < 0.01:
                now["len"] = self.pick(r, self.ports()[1])
            for k in range(self.p["ways"]):
                hold[k] -= 1
                if hold[k] < 0:
                    now["d"] ^= 1 << k
                    hold[k] = max(0, now["len"] + r.choice([-2, -1, 0, 1, 2, 4, 12]))
            yield dict(now)

    def pick(self, r, port):
        if port.name == "len":
            return min(ones(port.width), r.choice([0, 1, 2, 3, 5, 9, 14]))
        return super().pick(r, port)
