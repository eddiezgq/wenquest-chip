# -*- coding: utf-8 -*-
from .base import Block, Param, out


class ClkReset(Block):
    TYPE, GROUP = "clk_reset", "common"
    TITLE = ("复位与时钟节拍", "Reset and clock tick")
    ABOUT = (
        "复位引脚一拉低，内部马上复位；放开以后等几拍，跟着时钟沿一起放开。用了这一块，别的块的复位自动改用它放出来的。另外每 div 拍出一个节拍。",
        "Internal reset starts at once when the pin goes low and ends on a clock edge a few clocks after the pin is released. When this block "
        "is present, every other block uses its reset automatically. It also gives one tick every div clocks.",
    )
    PARAMS = {
        "stages": Param(2, 2, 3, zh="放开复位要等几级", en="Release stages"),
        "div": Param(50, 1, 16777216, zh="几拍出一个节拍", en="Clocks per tick"),
    }
    SETS = ({"stages": 2, "div": 1}, {"stages": 2, "div": 12}, {"stages": 3, "div": 16777216})
    DEPTH = 5

    @property
    def PROPS(self):
        t = {
            "p_now": ("引脚一复位，内部马上复位", "Internal reset follows the pin at once"),
            "p_late": ("放开以后正好等设定的级数", "Release comes exactly the set number of clocks later"),
            "p_tick": ("正好每 div 拍一个节拍", "Exactly one tick every div clocks"),
            "c_free": ("复位能放开", "Reset can be released"),
        }
        if self.p["div"] <= 30:
            t["c_tick"] = ("能出两个节拍", "Two ticks can come")
        return t

    def ports(self):
        return [out("rst_out", 1, "给别的块用的复位，低有效", "Reset for the other blocks, active low"), out("tick", 1, "节拍", "Tick")]

    def _w(self):
        return max(1, (self.p["div"] - 1).bit_length())

    def body(self):
        n, w = self.p["stages"], self._w()
        return """
    reg [{m}:0] go;     // 1 从低位一级一级传上来
    reg [{wm}:0] cnt;
    assign rst_out = go[{m}];
    assign tick = rst_out && cnt == {w}'d{end};
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin go <= {n}'d0; cnt <= {w}'d0; end
        else begin
            go <= {{go[{k}:0], 1'b1}};
            if (rst_out) cnt <= tick ? {w}'d0 : cnt + {w}'d1;
        end""".format(m=n - 1, k=n - 2, n=n, w=w, wm=w - 1, end=self.p["div"] - 1)

    def formal_regs(self):
        return """    reg [2:0] f_free;    // 放开以后过了几拍
    reg [{gap}:0] f_gap;    // 上个节拍以后（或刚放开以后）过了几拍
    reg f_ticked = 1'b0;
    always @(posedge clk) if (tick) f_ticked <= 1'b1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_free <= 0; f_gap <= 0; end
        else begin
            if (f_free != 3'd7) f_free <= f_free + 3'd1;
            if (rst_out) f_gap <= tick ? 0 : f_gap + 1;
        end""".replace("{gap}", "17" if self.p["div"] <= 65536 else "25")

    def formal(self):
        n = self.p["stages"]
        two = "\n            c_tick: cover (tick && f_ticked);" if self.p["div"] <= 30 else ""
        seen = " && ".join("go[{}] == (f_free > {})".format(k, k) for k in range(n))
        return """        p_now: assert (rst_n || (!rst_out && !tick));
        if (rst_n) begin
            p_late: assert (rst_out == (f_free >= {n}) && {seen});
            p_tick: assert (tick == (rst_out && f_gap == {end}) && f_gap <= {end} && f_gap == cnt && (rst_out || cnt == 0));
            c_free: cover (rst_out);{two}
        end""".format(n=n, end=self.p["div"] - 1, two=two, seen=seen)

    def reset(self):
        return {"go": 0, "cnt": 0}

    def out(self, s, i):
        up = s["go"] >> (self.p["stages"] - 1)
        return {"rst_out": up, "tick": int(up and s["cnt"] == self.p["div"] - 1)}

    def next(self, s, i):
        o = self.out(s, i)
        cnt = s["cnt"] if not o["rst_out"] else 0 if o["tick"] else s["cnt"] + 1
        return {"go": (s["go"] << 1 | 1) & ((1 << self.p["stages"]) - 1), "cnt": cnt}
