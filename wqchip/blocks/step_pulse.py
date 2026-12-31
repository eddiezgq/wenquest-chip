# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class StepPulse(Block):
    TYPE, GROUP = "step_pulse", "motor"
    TITLE = ("步进脉冲", "Step pulse generator")
    ABOUT = (
        "给一次启动，发出指定个数的脉冲：先摆好方向，等 setup 拍，再一个接一个地高 high 拍、低 low 拍（写 0 当 1）。"
        "中途叫停，发完手上这一个再停。",
        "One start sends the given number of pulses: direction first, then setup clocks, then high for high clocks and low for low clocks "
        "each (0 counts as 1). A stop request ends the run after the current pulse.",
    )
    PARAMS = {
        "count_bits": Param(16, 4, 24, zh="脉冲个数的位数", en="Bits of the pulse count"),
        "time_bits": Param(16, 4, 20, zh="时间设定的位数", en="Bits of the time settings"),
    }
    SETS = ({"count_bits": 4, "time_bits": 4}, {"count_bits": 16, "time_bits": 16}, {"count_bits": 24, "time_bits": 20})
    PROPS = {
        "p_total": ("没人叫停，发出的脉冲正好是指定的个数", "Without a stop, exactly the requested number of pulses is sent"),
        "p_sum": ("已发的加剩下的等于总数", "Sent plus remaining equals the total"),
        "p_high": ("每个脉冲的高电平正好是设定的长度", "Every pulse is high for exactly the set time"),
        "p_low": ("两个脉冲之间的低电平正好是设定的长度", "The low time between pulses is exactly as set"),
        "p_lead": ("方向摆好以后，等够 setup 拍才发第一个脉冲", "The first pulse waits the full setup time after direction is set"),
        "p_dir": ("运行中方向不变", "Direction never changes during a run"),
        "p_quiet": ("空闲时不出脉冲", "No pulses while idle"),
        "p_time": ("内部倒计时和从外面数的一样", "The internal timer agrees with time counted from outside"),
        "c_two": ("能发完两个脉冲", "Two pulses can be completed"),
        "c_stop": ("能中途叫停", "Can be stopped on the way"),
    }
    DEPTH = 2

    def ports(self):
        n, t = self.p["count_bits"], self.p["time_bits"]
        return [
            inp("start", 1, "启动", "Start"),
            inp("stop", 1, "叫停", "Stop"),
            inp("dir_in", 1, "方向", "Direction"),
            inp("count", n, "发几个脉冲", "Number of pulses"),
            inp("setup", t, "方向提前几拍", "Direction setup time"),
            inp("high", t, "高电平几拍", "High time"),
            inp("low", t, "低电平几拍", "Low time"),
            out("step", 1, "脉冲", "Step pulse"),
            out("dir", 1, "方向", "Direction"),
            out("busy", 1, "正在发", "Running"),
            out("done", 1, "发完或停下，出一拍", "Finished or stopped, one clock"),
            out("left", n, "还剩几个", "Pulses left"),
        ]

    def body(self):
        n, t = self.p["count_bits"], self.p["time_bits"]
        return """
    localparam [1:0] IDLE = 2'd0, SETUP = 2'd1, HIGH = 2'd2, LOW = 2'd3;
    reg [1:0] st;
    reg [{tm}:0] t, high_r, low_r;  // 倒计时；这一趟用的高、低时间
    reg [{nm}:0] left_r;
    reg dir_r, stop_r, done_r;
    wire last = t == {t}'d1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= IDLE; t <= {t}'d1; high_r <= {t}'d1; low_r <= {t}'d1; left_r <= {n}'d0;
            dir_r <= 1'b0; stop_r <= 1'b0; done_r <= 1'b0;
        end else begin
            done_r <= 1'b0;
            if (st == IDLE) begin
                stop_r <= 1'b0;
                if (start && count != {n}'d0) begin
                    st <= SETUP; dir_r <= dir_in; left_r <= count;
                    t <= (setup == {t}'d0) ? {t}'d1 : setup;
                    high_r <= (high == {t}'d0) ? {t}'d1 : high;
                    low_r <= (low == {t}'d0) ? {t}'d1 : low;
                end
            end else begin
                if (stop) stop_r <= 1'b1;
                if (!last) t <= t - {t}'d1;
                else case (st)
                    HIGH: begin st <= LOW; t <= low_r; left_r <= left_r - {n}'d1; end
                    default:  // 摆好方向以后，或者一个脉冲发完以后
                        if (left_r == {n}'d0 || stop_r) begin st <= IDLE; done_r <= 1'b1; end
                        else begin st <= HIGH; t <= high_r; end
                endcase
            end
        end
    assign step = st == HIGH;
    assign dir = dir_r;
    assign busy = st != IDLE;
    assign done = done_r;
    assign left = left_r;""".format(n=n, t=t, nm=n - 1, tm=t - 1)

    def formal_regs(self):
        n, t = self.p["count_bits"], self.p["time_bits"]
        return """    reg [{nm}:0] f_all, f_sent;      // 总数；从外面数的上升沿个数
    reg [{t}:0] f_same, f_setup;    // 引脚保持现在的样子几拍了；这一趟的方向提前量
    reg f_was, f_halt;
    wire f_go = !busy && start && count != 0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_all <= 0; f_sent <= 0; f_same <= 0; f_setup <= 1; f_was <= 1'b0; f_halt <= 1'b0; end
        else begin
            f_was <= step;
            if (f_go) begin f_all <= count; f_sent <= 0; f_same <= 0; f_setup <= setup == 0 ? 1 : setup; f_halt <= 1'b0; end
            else begin
                if (step && !f_was) f_sent <= f_sent + 1;
                f_same <= !busy ? f_same : step != f_was ? 1 : f_same + 1;
                if (busy && stop) f_halt <= 1'b1;
            end
        end
    wire [{nm}:0] f_now = f_sent + (step && !f_was);  // 算上这一拍刚起来的
    wire [{t}:0] f_held = step != f_was ? 0 : f_same;  // 这一拍之前，已经这样几拍
    wire [{t}:0] f_goal = st == SETUP ? f_setup : st == HIGH ? high_r : low_r;""".format(nm=n - 1, t=t)

    def formal(self):
        return """        if (f_ok) begin
            p_total: assert (!done || f_halt || f_now == f_all);
            p_high: assert (!(f_was && !step) || $past(f_held) + 1 == high_r);
            p_low: assert (!(step && !f_was && f_sent != 0) || $past(f_held) + 1 == low_r);
            p_lead: assert (!(step && !f_was && f_sent == 0) || $past(f_held) + 1 == f_setup);
            p_dir: assert (!($past(busy) && busy) || dir == $past(dir));
            c_two: cover (done && f_now == 2);
            c_stop: cover (done && f_now == 1 && f_all == 2);
        end
        if (rst_n) begin
            p_quiet: assert (busy || !step);
            p_sum: assert (!busy || (f_now + left == f_all + step && f_halt == stop_r && (!step || left != 0) && left <= f_all));
            p_time: assert (t != 0 && high_r != 0 && low_r != 0 && (!busy || (st == HIGH) == step)
                && (!busy || (f_held + t == f_goal && f_held < f_goal))
                && (st != SETUP || (f_now == 0 && !f_was)) && (st != LOW || f_now != 0)
                && (!done || (!busy && (f_halt || left == 0) && f_now + left == f_all)) && (busy || !f_was));
        end"""

    def guide(self):
        return "    always @* begin assume (rst_n == f_past); assume (count == 2); assume (setup == 2); assume (high == 2); assume (low == 1); end"

    def reset(self):
        return {"st": 0, "t": 1, "high": 1, "low": 1, "left": 0, "dir": 0, "stop": 0, "done": 0}

    def out(self, s, i):
        return {"step": int(s["st"] == 2), "dir": s["dir"], "busy": int(s["st"] != 0), "done": s["done"], "left": s["left"]}

    def next(self, s, i):
        t = dict(s, done=0)
        if s["st"] == 0:
            t["stop"] = 0
            if i["start"] and i["count"]:
                t.update(st=1, dir=i["dir_in"], left=i["count"], t=i["setup"] or 1, high=i["high"] or 1, low=i["low"] or 1)
            return t
        if i["stop"]:
            t["stop"] = 1
        if s["t"] != 1:
            t["t"] = s["t"] - 1
        elif s["st"] == 2:
            t.update(st=3, t=s["low"], left=s["left"] - 1)
        elif s["left"] == 0 or s["stop"]:
            t.update(st=0, done=1)
        else:
            t.update(st=2, t=s["high"])
        return t

    def stimulus(self, r, n):
        top = ones(self.p["time_bits"])
        now = {k: 1 for k in ("count", "setup", "high", "low", "dir_in")}
        for _ in range(n):
            if r.random() < 0.05:
                now["dir_in"] ^= 1
                now["count"] = r.choice([0, 1, 2, 3, 5, 9])
                for k in ("setup", "high", "low"):
                    now[k] = min(top, r.choice([0, 1, 2, 3, 6, 11, 17]))
            if r.random() < 0.004:  # 偶尔来个很长的、个数很多的：高位才用得到
                now[r.choice(["setup", "high", "low"])] = r.choice([min(top, r.randint(100, 600)), 1 << r.randrange(self.p["time_bits"])])
                now["count"] = r.randint(1, ones(self.p["count_bits"]))
            yield dict(now, start=int(r.random() < 0.1), stop=int(r.random() < 0.01))
