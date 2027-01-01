# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class Compare(Block):
    TYPE, GROUP = "compare", "common"
    TITLE = ("到值比较", "Compare with a set value")
    ABOUT = (
        "盯着一个数（计数、位置、周期），到了设定值就出一拍 hit，只出一次；离开再回来才出第二次。另给“正好相等”和“超过”两个状态，"
        "“超过”按不带符号的数比。结果都晚一拍。使能的那一刻要是已经相等，也算到了。",
        "Watches a number (a count, a position, a period) and gives one clock of hit when it reaches the set value; it must leave and come back "
        "to hit again. It also shows equal and above, where above compares unsigned numbers. Results come one clock late. "
        "If they are already equal when it is enabled, that counts as reaching it.",
    )
    PARAMS = {"bits": Param(32, 4, 32, zh="位数", en="Width")}
    SETS = ({"bits": 4}, {"bits": 16}, {"bits": 32})
    PROPS = {
        "p_same": ("相等标志说的就是上一拍相不相等", "same says exactly whether the two were equal one clock ago"),
        "p_above": ("超过标志说的就是上一拍超没超过", "above says exactly whether the value was larger one clock ago"),
        "p_every": ("每次刚到设定值，一定出 hit", "Every arrival at the set value gives a hit"),
        "p_true": ("没到设定值，绝不出 hit", "No hit without an arrival"),
        "p_once": ("到一次只出一拍", "One arrival gives only one clock"),
        "p_off": ("没使能时什么都不出", "Nothing comes out while disabled"),
        "c_hit": ("能到设定值", "The set value can be reached"),
        "c_again": ("离开再回来能再出一次", "Can hit again after leaving"),
        "c_above": ("能超过", "Can go above"),
    }
    DEPTH = 3

    def ports(self):
        n = self.p["bits"]
        return [
            inp("en", 1, "使能", "Enable"),
            inp("value", n, "盯着的数", "Number to watch"),
            inp("at", n, "设定值", "Set value"),
            out("hit", 1, "刚到设定值，出一拍", "Just reached, one clock"),
            out("same", 1, "正好相等", "Equal"),
            out("above", 1, "超过设定值", "Above the set value"),
        ]

    def body(self):
        return """
    reg hit_r, same_r, above_r;
    wire now = en & (value == at);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin hit_r <= 1'b0; same_r <= 1'b0; above_r <= 1'b0; end
        else begin
            hit_r <= now & ~same_r;
            same_r <= now;
            above_r <= en & (value > at);
        end
    assign hit = hit_r;
    assign same = same_r;
    assign above = above_r;"""

    def formal_regs(self):
        return """    reg f_hit;  // 出过一次 hit，而且已经离开
    always @(posedge clk or negedge rst_n)
        if (!rst_n) f_hit <= 1'b0;
        else if (hit) f_hit <= 1'b1;"""

    def formal(self):
        return """        if (f_ok) begin
            p_same: assert (same == ($past(en) && $past(value) == $past(at)));
            p_above: assert (above == ($past(en) && $past(value) > $past(at)));
            p_every: assert (!(same && !$past(same)) || hit);
            p_true: assert (!hit || (same && !$past(same)));
            p_once: assert (!(hit && $past(hit)));
            p_off: assert ($past(en) || !(hit || same || above));
            c_hit: cover (hit);
            c_again: cover (hit && f_hit);
            c_above: cover (above);
        end"""

    def reset(self):
        return {"hit": 0, "same": 0, "above": 0}

    def out(self, s, i):
        return dict(s)

    def next(self, s, i):
        now = int(bool(i["en"]) and i["value"] == i["at"])
        return {"hit": int(now and not s["same"]), "same": now, "above": int(bool(i["en"]) and i["value"] > i["at"])}

    def stimulus(self, r, n):
        """盯着的数在设定值附近走，才碰得上"""
        top, en = ones(self.p["bits"]), 1
        at = value = r.randint(0, top)
        for _ in range(n):
            if r.random() < 0.02:
                at = self.pick(r, self.inputs()[2])
            x = r.random()
            if x < 0.6:
                value = max(0, min(top, value + r.choice([-1, 0, 1])))
            elif x < 0.75:
                value = max(0, min(top, at + r.choice([-2, -1, 0, 1, 2])))
            elif x < 0.8:
                value = at ^ (1 << r.randrange(self.p["bits"]))  # 只差一位，每一位都要比到
            if r.random() < (0.02 if en else 0.3):
                en ^= 1
            yield {"en": en, "value": value, "at": at}
