# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class Counter(Block):
    TYPE, GROUP = "counter", "encoder"
    TITLE = ("加减计数器", "Up/down counter")
    ABOUT = (
        "走一步加一或减一，可以清零、置数，可以在某个时刻把当时的数锁存下来。同一拍几件事一起来：置数优先，其次清零，最后计数。",
        "Counts up or down one per step, can be cleared, loaded, and latched at a chosen moment. "
        "If several happen at once, load wins, then clear, then counting.",
    )
    PARAMS = {
        "bits": Param(32, 4, 32, zh="位数", en="Width"),
        "at_end": Param("wrap", choices=("wrap", "stop"), zh="到头以后：wrap 回绕，stop 停住", en="At the end: wrap around or stop"),
    }
    SETS = ({"bits": 4, "at_end": "stop"}, {"bits": 32, "at_end": "wrap"}, {"bits": 32, "at_end": "stop"})
    PROPS = {
        "p_hold": ("没人叫它动就不动", "Nothing asked, nothing changes"),
        "p_step": ("走一步正好差一", "A step changes the count by exactly one"),
        "p_end": ("到头以后按设定回绕或停住", "At the end it wraps or stops, as set"),
        "p_load": ("置数优先于一切", "Load wins over everything"),
        "p_clear": ("清零优先于计数", "Clear wins over counting"),
        "p_mark": ("锁存的是那一拍的计数，平时不变", "The latch keeps the count of that clock and nothing else changes it"),
        "c_top": ("能走到最大", "Can reach the top"),
        "c_zero": ("能走回零", "Can come back to zero"),
    }
    DEPTH = 2

    def ports(self):
        n = self.p["bits"]
        return [
            inp("step", 1, "走一步", "One step"),
            inp("up", 1, "1 加，0 减", "1 = up, 0 = down"),
            inp("clear", 1, "清零", "Clear"),
            inp("load", 1, "置数", "Load"),
            inp("din", n, "置成多少", "Value to load"),
            inp("mark", 1, "锁存这一刻的计数", "Latch the count now"),
            out("q", n, "计数", "Count"),
            out("marked", n, "锁存下来的计数", "Latched count"),
        ]

    def body(self):
        n = self.p["bits"]
        stop = " && q_r != (up ? {{{n}{{1'b1}}}} : {{{n}{{1'b0}}}})".format(n=n) if self.p["at_end"] == "stop" else ""
        return """
    reg [{m}:0] q_r, mark_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q_r <= {n}'d0; mark_r <= {n}'d0; end
        else begin
            if (load) q_r <= din;
            else if (clear) q_r <= {n}'d0;
            else if (step{stop}) q_r <= q_r + (up ? {n}'d1 : {{{n}{{1'b1}}}});  // 一个加法器加 ±1
            if (mark) mark_r <= q_r;
        end
    assign q = q_r;
    assign marked = mark_r;""".format(n=n, m=n - 1, stop=stop)

    def formal(self):
        n = self.p["bits"]
        end = "$past(q)" if self.p["at_end"] == "stop" else "($past(up) ? {n}'d0 : {{{n}{{1'b1}}}})".format(n=n)
        return """        if (f_ok) begin
            p_load: assert (!$past(load) || q == $past(din));
            if (!$past(load)) begin
                p_clear: assert (!$past(clear) || q == 0);
                if (!$past(clear)) begin
                    p_hold: assert ($past(step) || q == $past(q));
                    if ($past(step) && $past(q) == ($past(up) ? {{{n}{{1'b1}}}} : {n}'d0)) p_end: assert (q == {end});
                    else if ($past(step)) p_step: assert ($past(up) ? q == $past(q) + {n}'d1 : q == $past(q) - {n}'d1);
                end
            end
            p_mark: assert (marked == ($past(mark) ? $past(q) : $past(marked)));
            c_top: cover (&q && !$past(load) && $past(step));
            c_zero: cover (q == 0 && !$past(load) && !$past(clear) && $past(step));
        end""".format(n=n, end=end)

    def reset(self):
        return {"q": 0, "marked": 0}

    def out(self, s, i):
        return dict(s)

    def next(self, s, i):
        q, top = s["q"], ones(self.p["bits"])
        if i["load"]:
            q = i["din"]
        elif i["clear"]:
            q = 0
        elif i["step"]:
            q += 1 if i["up"] else -1
            q = min(top, max(0, q)) if self.p["at_end"] == "stop" else q & top
        return {"q": q, "marked": s["q"] if i["mark"] else s["marked"]}

    def stimulus(self, r, n):
        top, now = ones(self.p["bits"]), {"up": 1, "din": 0}
        for _ in range(n):
            if r.random() < 0.05:
                now["up"] ^= 1
            if r.random() < 0.1:
                now["din"] = r.choice([0, 1, 2, top, top - 1, top - 2, r.randint(0, top)])
            yield dict(now, step=int(r.random() < 0.7), clear=int(r.random() < 0.03), load=int(r.random() < 0.06),
                       mark=int(r.random() < 0.1))  # fmt: skip
