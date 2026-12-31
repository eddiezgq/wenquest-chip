# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class PwmCenter(Block):
    TYPE, GROUP = "pwm_center", "motor"
    TITLE = ("中心对齐 PWM", "Centre-aligned PWM")
    ABOUT = (
        "计数从 0 升到 top 再降回 0，一个来回是 2×top 拍。每对输出一上一下互补，切换之间两个都关，至少关 dead 拍（写 0 当 1）。"
        "占空比、周期、死区都在计数回到 0 时才换新值。kill 拉高后下一拍全部关断。",
        "The count goes from 0 up to top and back, 2 x top clocks per period. Each pair is complementary, and both sides stay off for "
        "at least dead clocks at every change (0 counts as 1). Duty, period and dead time take new values only when the count is back at 0. "
        "When kill goes high every output is off on the next clock.",
    )
    PARAMS = {
        "pairs": Param(3, 1, 3, zh="几对输出", en="Number of output pairs"),
        "bits": Param(10, 6, 12, zh="分辨率位数", en="Resolution in bits"),
    }
    SETS = ({"pairs": 1, "bits": 6}, {"pairs": 3, "bits": 10}, {"pairs": 3, "bits": 12})
    PROPS = {
        "p_never_both": ("同一对的上管和下管绝不同时导通", "The two sides of a pair are never on together"),
        "p_dead": ("任何一次导通之前，两个都关够了死区", "Before any side turns on, both have been off for the full dead time"),
        "p_wait": ("死区计数和从外面数的关断时间对得上", "The dead-time counter agrees with the off time counted from outside"),
        "p_off": ("要求关断的下一拍，全部关断", "One clock after a stop request everything is off"),
        "p_shadow": ("占空比、周期、死区只在计数回到 0 时换", "Duty, period and dead time change only at count 0"),
        "p_count": ("计数一次只走一步", "The count moves by one step at a time"),
        "p_top": ("计数不超过 top", "The count never passes top"),
        "c_hi": ("上管能开", "The high side can turn on"),
        "c_lo": ("上管开过以后下管能开", "The low side can turn on after the high side"),
        "c_dead": ("死区真的插进去了", "Dead time is really inserted"),
    }
    DEPTH = 2
    EXCUSED = {
        "const1 A[0] | if (!en) begin cnt <= 10'd0; down <= 1'b0; end": "没使能时计数停在 0，方向位要等计数离开 0 才用，而离开那一拍会重新置成往上",
    }

    def ports(self):
        n, b = self.p["pairs"], self.p["bits"]
        return [
            inp("en", 1, "使能", "Enable"),
            inp("kill", 1, "强制关断", "Force everything off"),
            inp("top", b, "计数最大值", "Top of the count"),
            inp("dead", 8, "死区，几拍", "Dead time in clocks"),
            inp("duty", n * b, "占空比，一对接一对，低位是第 0 对", "Duty values, pair 0 in the low bits"),
            out("hi", n, "上管", "High side"),
            out("lo", n, "下管", "Low side"),
            out("start", 1, "计数在 0，新一轮开始", "Count is 0, a new period starts"),
        ]

    def body(self):
        n, b = self.p["pairs"], self.p["bits"]
        t = ["""
    reg [{m}:0] cnt, top_r;    // 计数；这一轮用的最大值
    reg [7:0] dead_r;
    reg down;                  // 正在往下数
    wire fresh = !en || cnt == {b}'d0;  // 这一拍换新值
    wire shut = !en || kill;
    assign start = en && cnt == {b}'d0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin cnt <= {b}'d0; top_r <= {b}'d0; dead_r <= 8'd0; down <= 1'b0; end
        else begin
            if (fresh) begin top_r <= top; dead_r <= dead; end
            if (!en) begin cnt <= {b}'d0; down <= 1'b0; end
            else if (cnt == {b}'d0) begin cnt <= (top != {b}'d0) ? {b}'d1 : {b}'d0; down <= 1'b0; end
            else if (down || cnt >= top_r) begin cnt <= cnt - {b}'d1; down <= 1'b1; end
            else cnt <= cnt + {b}'d1;
        end""".format(b=b, m=b - 1)]  # fmt: skip
        for k in range(n):
            t.append("""
    // 第 {k} 对
    reg [{m}:0] duty{k};
    reg [7:0] wait{k};          // 死区还剩几拍
    reg want{k}, hi{k}, lo{k};
    wire raw{k} = cnt < duty{k};
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin duty{k} <= {b}'d0; wait{k} <= 8'd0; want{k} <= 1'b0; hi{k} <= 1'b0; lo{k} <= 1'b0; end
        else begin
            if (fresh) duty{k} <= duty[{h}:{l}];
            if (shut || raw{k} != want{k}) begin want{k} <= raw{k}; wait{k} <= dead_r; hi{k} <= 1'b0; lo{k} <= 1'b0; end
            else if (wait{k} > 8'd1) begin wait{k} <= wait{k} - 8'd1; hi{k} <= 1'b0; lo{k} <= 1'b0; end
            else begin hi{k} <= want{k}; lo{k} <= ~want{k}; end
        end""".format(k=k, b=b, m=b - 1, h=(k + 1) * b - 1, l=k * b))
        every = range(n - 1, -1, -1)
        t.append("    assign hi = {{{}}};\n    assign lo = {{{}}};".format(", ".join("hi%d" % k for k in every), ", ".join("lo%d" % k for k in every)))
        return "\n".join(t)

    def formal_regs(self):
        t = []
        for k in range(self.p["pairs"]):
            t.append("""    reg [8:0] f_rest{k};  // 从外面数：到现在连续几拍两个都关
    reg [7:0] f_need{k};  // 最近一次该留多少死区
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_rest{k} <= 9'd0; f_need{k} <= 8'd0; end
        else begin
            f_rest{k} <= (hi{k} | lo{k}) ? 9'd0 : (&f_rest{k}) ? f_rest{k} : f_rest{k} + 9'd1;
            if (shut || raw{k} != want{k}) f_need{k} <= dead_r;
        end""".format(k=k))
        return "\n".join(t)

    def formal(self):
        n = self.p["pairs"]

        def every(form):
            return "\n                && ".join("({})".format(form.format(k=k)) for k in range(n))

        return """        if (f_ok) begin
            p_dead: assert ({dead});
            p_off: assert (!$past(shut) || (hi == 0 && lo == 0));
            p_shadow: assert ($past(fresh) || (top_r == $past(top_r) && dead_r == $past(dead_r)
                && {shadow}));
            p_count: assert ((cnt == $past(cnt) || cnt == $past(cnt) + 1 || cnt == $past(cnt) - 1 || !$past(en)));
            c_hi: cover (hi0);
            c_lo: cover (f_seen && lo0);
            c_dead: cover (f_seen && lo0 && $past(lo0) == 0 && f_need0 == 8'd3);
        end
        if (rst_n) begin
            p_never_both: assert ((hi & lo) == 0 && {side});
            p_wait: assert ({wait});
            p_top: assert (cnt <= top_r);
        end""".format(
            dead=every("!((hi{k} && !$past(hi{k})) || (lo{k} && !$past(lo{k}))) || ($past(f_rest{k}) + 10'd1 >= {{2'b0, f_need{k}}} && !$past(hi{k}) && !$past(lo{k}))"),
            shadow=every("duty{k} == $past(duty{k})"),
            side=every("(!hi{k} || want{k}) && (!lo{k} || !want{k}) && (!(hi{k} || lo{k}) || wait{k} <= 1)"),
            wait=every("hi{k} || lo{k} || {{2'b0, wait{k}}} + {{1'b0, f_rest{k}}} >= {{2'b0, f_need{k}}}"),
        )

    def guide(self):
        return """    reg f_seen = 1'b0;
    always @(posedge clk) if (hi0) f_seen <= 1'b1;
    always @* begin assume (rst_n == f_past); assume (en); assume (!kill); assume (top == 6); assume (dead == 3); assume (duty == 4); end"""

    def verilog(self, name, regs=True):
        text = super().verilog(name, regs)
        # f_seen 只在带引导的那一遍里有；另一遍 cover 都去掉了，给个常数
        return text.replace("    initial assume (!rst_n);\n", "    initial assume (!rst_n);\n`ifndef GUIDE\n    wire f_seen = 1'b0;\n`endif\n")

    def reset(self):
        z = (0,) * self.p["pairs"]
        return {"cnt": 0, "top": 0, "dead": 0, "down": 0, "duty": z, "wait": z, "want": z, "hi": z, "lo": z}

    def out(self, s, i):
        return {
            "hi": sum(v << k for k, v in enumerate(s["hi"])),
            "lo": sum(v << k for k, v in enumerate(s["lo"])),
            "start": int(i["en"] and s["cnt"] == 0),
        }

    def next(self, s, i):
        b = self.p["bits"]
        t = dict(s)
        fresh = not i["en"] or s["cnt"] == 0
        if fresh:
            t["top"], t["dead"] = i["top"], i["dead"]
        if not i["en"]:
            t["cnt"], t["down"] = 0, 0
        elif s["cnt"] == 0:
            t["cnt"], t["down"] = int(i["top"] != 0), 0
        elif s["down"] or s["cnt"] >= s["top"]:
            t["cnt"], t["down"] = s["cnt"] - 1, 1
        else:
            t["cnt"] = s["cnt"] + 1
        rows = []
        for k in range(self.p["pairs"]):
            duty, left, want = s["duty"][k], s["wait"][k], s["want"][k]
            raw = int(s["cnt"] < duty)
            new = i["duty"] >> k * b & ones(b) if fresh else duty
            if not i["en"] or i["kill"] or raw != want:
                rows.append((new, s["dead"], raw, 0, 0))
            elif left > 1:
                rows.append((new, left - 1, want, 0, 0))
            else:
                rows.append((new, left, want, want, 1 - want))
        t["duty"], t["wait"], t["want"], t["hi"], t["lo"] = zip(*rows, strict=True)
        return t

    def stimulus(self, r, n):
        b, k = self.p["bits"], self.p["pairs"]
        now = {"en": 1, "kill": 0, "top": 9, "dead": 2, "duty": 0}
        for _ in range(n):
            if r.random() < 0.01:
                now["en"] ^= 1
            elif not now["en"] and r.random() < 0.2:
                now["en"] = 1
            now["kill"] = int(r.random() < (0.6 if now["kill"] else 0.01))
            if r.random() < 0.02:
                now["top"] = r.choice([0, 1, 2, 7, 20, 33, ones(b)])
            if r.random() < 0.02:
                now["dead"] = r.choice([0, 1, 2, 3, 6, 9, 15, 40, 200, r.randint(0, 255)])
            if r.random() < 0.05:
                now["duty"] = sum(r.choice([0, 1, now["top"] // 2, now["top"], min(ones(b), now["top"] + 1), r.randint(0, ones(b))]) << j * b
                                  for j in range(k))  # fmt: skip
            yield dict(now)
