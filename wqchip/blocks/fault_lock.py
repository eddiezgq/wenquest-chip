# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out, rng


class FaultLock(Block):
    TYPE, GROUP = "fault_lock", "motor"
    TITLE = ("故障封锁", "Fault lockout")
    ABOUT = (
        "故障信号先同步，再要求连续 len+1 拍都在，才算数；算数的下一拍起输出全部关断，并一直关着，直到有人写清除而且故障已经没了。",
        "A fault is synchronised and must last len+1 clocks to count. From the next clock on every output is off and stays off "
        "until someone clears it and the fault is gone.",
    )
    PARAMS = {
        "ways": Param(1, 1, 4, zh="几路故障", en="Number of faults"),
        "len_bits": Param(4, 1, 8, zh="滤波长度的位数", en="Bits of the filter length"),
        "outs": Param(6, 1, 8, zh="管几路输出", en="Number of outputs it guards"),
    }
    SETS = ({"ways": 1, "len_bits": 1, "outs": 1}, {"ways": 2, "len_bits": 4, "outs": 6}, {"ways": 4, "len_bits": 8, "outs": 8})
    PROPS = {
        "p_off": ("封锁时输出必定全关", "While locked every output is off"),
        "p_pass": ("没封锁时输出原样通过", "While not locked outputs pass unchanged"),
        "p_stay": ("没人清除绝不自己恢复", "It never recovers by itself"),
        "p_still": ("故障还在就清不掉", "It cannot be cleared while the fault is present"),
        "p_catch": ("够长的故障一定抓住", "A fault that lasts long enough is always caught"),
        "p_short": ("短于设定的干扰不会误封", "A disturbance shorter than the setting never locks"),
        "p_count": ("内部计数和从外面数的一样", "The internal count equals the count seen from outside"),
        "c_lock": ("能封锁", "Can lock"),
        "c_free": ("封锁以后能清除", "Can be cleared after locking"),
    }
    DEPTH = 3

    def ports(self):
        w = self.p["ways"]
        return [
            inp("fault", w, "故障信号，高有效", "Fault inputs, active high"),
            inp("len", self.p["len_bits"], "滤波长度", "Filter length"),
            inp("clear", 1, "清除", "Clear"),
            inp("d", self.p["outs"], "要管的输出", "Outputs to guard"),
            out("q", self.p["outs"], "管过的输出", "Guarded outputs", ["d"]),
            out("tripped", 1, "已封锁", "Locked"),
            out("which", w, "是哪一路", "Which fault"),
        ]

    def body(self):
        w, b = self.p["ways"], self.p["len_bits"]
        t = ["""
    reg {r}s0, s1, held;  // 两级同步；封锁记录
    wire {r}hit;""".format(r=rng(w))]
        for k in range(w):
            bit = "[{}]".format(k) if w > 1 else ""
            t.append("""    reg {r}c{k};  // 第 {k} 路：已经连续几拍
    assign hit{i} = s1{i} && c{k} >= len;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) c{k} <= {b}'d0;
        else if (!s1{i}) c{k} <= {b}'d0;
        else if (c{k} != {{{b}{{1'b1}}}}) c{k} <= c{k} + {b}'d1;""".format(r=rng(b), k=k, i=bit, b=b))
        t.append("""    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s0 <= {w}'d0; s1 <= {w}'d0; held <= {w}'d0; end
        else begin s0 <= fault; s1 <= s0; held <= hit | (clear ? {w}'d0 : held); end
    assign which = held;
    assign tripped = |held;
    assign q = d & {{{o}{{~tripped}}}};""".format(w=w, o=self.p["outs"]))
        return "\n".join(t)

    def formal_regs(self):
        w = self.p["ways"]
        t = ["    reg f_locked = 1'b0;\n    always @(posedge clk) if (tripped) f_locked <= 1'b1;"]
        for k in range(w):
            bit = "[{}]".format(k) if w > 1 else ""
            t.append("""    reg [8:0] f_run{k};  // 从外面数：第 {k} 路故障连续几拍（同步以后）
    always @(posedge clk or negedge rst_n)
        if (!rst_n) f_run{k} <= 9'd0;
        else f_run{k} <= !s1{i} ? 9'd0 : (&f_run{k}) ? f_run{k} : f_run{k} + 9'd1;""".format(k=k, i=bit))
        return "\n".join(t)

    def formal(self):
        w, top = self.p["ways"], ones(self.p["len_bits"])

        def every(form):
            return "\n                && ".join("({})".format(form.format(k=k, i="[{}]".format(k) if w > 1 else "", top=top)) for k in range(w))

        return """        if (f_ok) begin
            p_stay: assert ($past(clear) || (which & $past(which)) == $past(which));
            p_still: assert ((which & $past(hit)) == $past(hit));
            p_catch: assert ({catch});
            p_short: assert ({short});
            c_free: cover (f_locked && !tripped);
        end
        if (rst_n) begin
            p_off: assert (!tripped || q == 0);
            p_pass: assert (tripped || q == d);
            p_count: assert (s1 == s1 && {count});
            c_lock: cover (tripped && len != 0);
        end""".format(
            catch=every("!($past(s1{i}) && $past(f_run{k}) >= $past(len)) || which{i}"),
            short=every("!(which{i} && !$past(which{i})) || ($past(s1{i}) && $past(f_run{k}) >= $past(len))"),
            count=every("f_run{k} >= {top} ? c{k} == {top} : c{k} == f_run{k}"),
        )

    def reset(self):
        return {"s0": 0, "s1": 0, "held": 0, "c": (0,) * self.p["ways"]}

    def out(self, s, i):
        return {"q": 0 if s["held"] else i["d"], "tripped": int(s["held"] != 0), "which": s["held"]}

    def next(self, s, i):
        top, hit, c = ones(self.p["len_bits"]), 0, []
        for k, v in enumerate(s["c"]):
            on = s["s1"] >> k & 1
            hit |= (on and v >= i["len"]) << k
            c.append(min(top, v + 1) if on else 0)
        return {"s0": i["fault"], "s1": s["s0"], "held": hit | (0 if i["clear"] else s["held"]), "c": tuple(c)}

    def stimulus(self, r, n):
        """故障多数时候没有，来了长短不一；清除偶尔来"""
        now, left = {"fault": 0, "len": 1}, [5] * self.p["ways"]
        for _ in range(n):
            if r.random() < 0.01:
                now["len"] = min(ones(self.p["len_bits"]), r.choice([0, 1, 2, 5, 9, 15, 20]))
            for k in range(self.p["ways"]):
                left[k] -= 1
                if left[k] < 0:
                    now["fault"] ^= 1 << k
                    on = now["fault"] >> k & 1
                    left[k] = max(0, now["len"] + r.randint(-3, 3)) if on else r.randint(1, 60)
            yield dict(now, clear=int(r.random() < 0.08), d=r.randint(0, ones(self.p["outs"])))
