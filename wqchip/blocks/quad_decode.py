# -*- coding: utf-8 -*-
from .base import Block, Param, inp, out


class QuadDecode(Block):
    TYPE, GROUP = "quad_decode", "encoder"
    TITLE = ("正交解码", "Quadrature decoder")
    ABOUT = (
        "把编码器的 A、B 两相变成“走一步”和方向，A 超前 B 是正转；两相同时跳变报丢步，不计数。Z 相上升沿出一个脉冲。",
        "Turns encoder phases A and B into step and direction (A leading B is forward). Both phases changing at once reports "
        "a lost step and does not count. The rising edge of Z gives one pulse.",
    )
    PARAMS = {"times": Param(4, choices=(1, 2, 4), zh="几倍频", en="Edges counted per cycle")}
    SETS = ({"times": 1}, {"times": 2}, {"times": 4})
    PROPS = {
        "p_one": ("走一步，必定只有一相跳变", "A step means exactly one phase changed"),
        "p_way": ("方向和相位走的方向一致", "Direction matches the way the phase moved"),
        "p_lost": ("两相同时跳必报丢步，而且不计数", "Both phases at once always reports a lost step and never counts"),
        "p_quiet": ("两相都不动，不走步、不报错", "No phase change, no step and no error"),
        "p_off": ("没使能时不走步、不报错", "Disabled means no step and no error"),
        "p_every": ("该数的边沿一个不漏", "No edge that should count is missed"),
        "p_index": ("Z 相上升沿出且只出一个脉冲", "One pulse, and only one, for each rising edge of Z"),
        "p_dir": ("方向标志记住最近一步", "dir remembers the last step"),
        "p_boot": ("没对齐以前什么都不出", "Nothing comes out before alignment"),
        "c_up": ("能正转", "Can step forward"),
        "c_down": ("能反转", "Can step backward"),
        "c_lost": ("能报丢步", "Can report a lost step"),
        "c_index": ("能出 Z 脉冲", "Can give an index pulse"),
    }
    DEPTH = 3
    RESETS = 25

    def ports(self):
        i = ("a", "b", "en", "inv")
        return [
            inp("a", 1, "A 相，已滤波", "Phase A, filtered"),
            inp("b", 1, "B 相，已滤波", "Phase B, filtered"),
            inp("z", 1, "Z 相，已滤波", "Index, filtered"),
            inp("settled", 1, "滤波已稳定，复位后等它才开始", "Filter has settled; decoding starts after this"),
            inp("en", 1, "计数使能", "Count enable"),
            inp("inv", 1, "方向取反", "Invert direction"),
            inp("clear_on_index", 1, "Z 相脉冲时清零", "Clear on index"),
            out("step", 1, "走一步", "One step", ("a", "b", "en")),
            out("up", 1, "这一步是正转", "This step is forward", i),
            out("lost", 1, "丢步：两相同时跳变", "Lost step: both phases changed", ("a", "b", "en")),
            out("index", 1, "Z 相上升沿", "Rising edge of the index", ("z",)),
            out("clear", 1, "该清零了", "Clear now", ("z", "en", "clear_on_index")),
            out("dir", 1, "最近一步的方向，1 是正转", "Direction of the last step, 1 = forward"),
        ]

    def body(self):
        pick = {4: "da ^ db", 2: "da & ~db", 1: "da & ~db & ~b"}[self.p["times"]]
        return """
    reg pa, pb, pz;    // 上一拍
    reg [1:0] boot;    // 复位后等同步器填满
    reg armed;         // 已对齐，开始解码
    reg dir_q;
    wire da = armed & (a ^ pa), db = armed & (b ^ pb);
    assign step = en & ({pick});
    assign up = (step & ((da & (a ^ b)) | (db & ~(a ^ b)))) ^ inv;
    assign lost = en & da & db;
    assign index = armed & z & ~pz;
    assign clear = index & clear_on_index & en;
    assign dir = dir_q;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin pa <= 1'b0; pb <= 1'b0; pz <= 1'b0; boot <= 2'd0; armed <= 1'b0; dir_q <= 1'b1; end
        else begin
            pa <= a; pb <= b; pz <= z;
            if (boot != 2'd3) boot <= boot + 2'd1;
            else if (!armed && settled) armed <= 1'b1;
            if (step) dir_q <= up;
        end""".replace("{pick}", pick)

    def formal_regs(self):
        return """    // 相位编号：00→0、10→1、11→2、01→3，走一格就是加一或减一
    wire [1:0] f_now = {b, a ^ b}, f_was = {pb, pa ^ pb};
    wire [1:0] f_move = f_now - f_was;"""

    def formal(self):
        every = {
            4: "f_move[0]",
            2: "(a != $past(a) && b == $past(b))",
            1: "(a != $past(a) && b == $past(b) && !b)",
        }[self.p["times"]]
        return """        if (f_ok) begin
            p_one: assert (!step || ((a != $past(a)) ^ (b != $past(b))));
            p_way: assert (!step || (up ^ inv) == (f_move == 2'd1));
            p_lost: assert (!(armed && en && a != $past(a) && b != $past(b)) || (lost && !step));
            p_quiet: assert (!(a == $past(a) && b == $past(b)) || (!step && !lost));
            p_off: assert (en || (!step && !lost && !clear));
            p_every: assert (!(armed && en && EVERY) || step);
            p_index: assert (index == (armed && z && !$past(z)));
            p_dir: assert (dir == ($past(step) ? $past(up) : $past(dir)));
            c_up: cover (step && up && !inv);
            c_down: cover (step && !up && !inv);
            c_lost: cover (lost);
            c_index: cover (clear);
        end
        if (rst_n) p_boot: assert (armed || (!step && !lost && !index && !clear));""".replace("EVERY", every)

    def reset(self):
        return {"pa": 0, "pb": 0, "pz": 0, "boot": 0, "armed": 0, "dir": 1}

    def out(self, s, i):
        a, b = i["a"], i["b"]
        da, db = s["armed"] & (a ^ s["pa"]), s["armed"] & (b ^ s["pb"])
        pos = {(0, 0): 0, (1, 0): 1, (1, 1): 2, (0, 1): 3}
        counts = {4: da ^ db, 2: da & (1 - db), 1: da & (1 - db) & (1 - b)}[self.p["times"]]
        step = i["en"] & counts
        fwd = step and (pos[a, b] - pos[s["pa"], s["pb"]]) % 4 == 1
        index = s["armed"] & i["z"] & (1 - s["pz"])
        return {
            "step": step,
            "up": int(bool(fwd)) ^ i["inv"],
            "lost": i["en"] & da & db,
            "index": index,
            "clear": index & i["clear_on_index"] & i["en"],
            "dir": s["dir"],
        }

    def next(self, s, i):
        o = self.out(s, i)
        return {
            "pa": i["a"],
            "pb": i["b"],
            "pz": i["z"],
            "boot": min(3, s["boot"] + 1),
            "armed": s["armed"] | int(s["boot"] == 3 and i["settled"]),
            "dir": o["up"] if o["step"] else s["dir"],
        }

    def stimulus(self, r, n):
        """大多数时候让相位一格一格地走，偶尔两相一起跳"""
        ph, now = 0, {"z": 0, "settled": 0, "en": 1, "inv": 0, "clear_on_index": 0}
        for _ in range(n):
            x = r.random()
            ph = (ph + (1 if x < 0.3 else 3 if x < 0.5 else 2 if x < 0.55 else 0)) % 4
            for k, often in (("z", 0.2), ("settled", 0.3), ("en", 0.03), ("inv", 0.03), ("clear_on_index", 0.05)):
                if r.random() < often:
                    now[k] ^= 1
            a, b = ((0, 0), (1, 0), (1, 1), (0, 1))[ph]
            yield dict(now, a=a, b=b)
