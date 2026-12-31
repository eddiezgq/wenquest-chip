# -*- coding: utf-8 -*-
from .base import Block, Param, inp, out, rng


class Irq(Block):
    TYPE, GROUP = "irq", "common"
    TITLE = ("中断汇总", "Interrupt collector")
    ABOUT = (
        "每来一个事件就记下来，写清除才消；同一拍又来又清，留下事件。没屏蔽的里面有一个记着，就拉高中断。",
        "Each event is kept until cleared; if an event and its clear meet on one clock, the event stays. "
        "The interrupt is high while any enabled event is kept.",
    )
    PARAMS = {"ways": Param(4, 1, 16, zh="几路事件", en="Number of events")}
    SETS = ({"ways": 1}, {"ways": 4}, {"ways": 16})
    PROPS = {
        "p_keep": ("没清除的不丢", "Nothing is lost before it is cleared"),
        "p_catch": ("每个事件都记下，和清除撞上也不丢", "Every event is kept, even when it meets its clear"),
        "p_clear": ("清除只清该清的", "A clear removes only what it names"),
        "p_mask": ("屏蔽的不出声，没屏蔽的一定出声", "Masked events are silent, enabled ones always sound"),
        "p_true": ("没来过事件就不会有记录", "Nothing is kept that did not happen"),
        "c_irq": ("能出中断", "The interrupt can rise"),
    }
    DEPTH = 2

    def ports(self):
        n = self.p["ways"]
        return [
            inp("evt", n, "事件", "Events"),
            inp("mask", n, "开哪几路，1 是开", "Enabled events, 1 = on"),
            inp("clr", n, "清除哪几路", "Clear"),
            out("pend", n, "记着的事件", "Kept events"),
            out("irq", 1, "中断", "Interrupt", ["mask"]),
        ]

    def body(self):
        return """
    reg {r}held;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) held <= {n}'d0;
        else held <= (held & ~clr) | evt;
    assign pend = held;
    assign irq = |(held & mask);""".format(r=rng(self.p["ways"]), n=self.p["ways"])

    def formal(self):
        return """        if (f_ok) begin
            p_keep: assert (($past(pend) & ~$past(clr) & ~pend) == 0);
            p_catch: assert (($past(evt) & ~pend) == 0);
            p_clear: assert (($past(clr) & ~$past(evt) & pend) == 0);
            p_true: assert ((pend & ~$past(pend) & ~$past(evt)) == 0);
            c_irq: cover (irq);
        end
        if (rst_n) p_mask: assert (irq == ((pend & mask) != 0));"""

    def reset(self):
        return {"held": 0}

    def out(self, s, i):
        return {"pend": s["held"], "irq": int(s["held"] & i["mask"] != 0)}

    def next(self, s, i):
        return {"held": (s["held"] & ~i["clr"]) | i["evt"]}
