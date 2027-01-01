# -*- coding: utf-8 -*-
"""考试的功能用例：事先写好，AI 看不到。做出来的芯片要真能干需求说的事。

引脚、寄存器叫什么由 AI 定，所以这里从接线找：哪个寄存器字段接着步进块的 count，就往哪写个数。
动手只在引脚上：主控真的走 SPI、I²C，编码器真的转，串口真的一位位收。"""

from wqchip.live import Live


class Wrong(AssertionError):
    pass


def that(ok, why):
    if not ok:
        raise Wrong(why)


class Rig(Live):
    def __init__(self, chip):
        super().__init__(chip)
        self.regs = {r["name"]: r for r in chip.d["spec"].get("registers", [])}
        self.shadow = {n: r["reset"] if any(f.get("access", r["access"]) in ("rw", "load") for f in r["fields"]) else 0
                       for n, r in self.regs.items()}  # fmt: skip
        self.file = next((k for k, b in chip.blocks.items() if b.TYPE == "regfile"), None)

    def of(self, type_, n=None):
        ks = [k for k, b in self.c.blocks.items() if b.TYPE == type_]
        that(ks and (n is None or len(ks) == n), "该有 {} 个 {}，实际 {} 个".format(n or "至少 1", type_, len(ks)))
        return ks

    def p(self, k, name):
        return self.c.blocks[k].p[name]

    def field(self, port):
        """regs 的输出 → (寄存器, 低位, 访问方式)"""
        for r in self.regs.values():
            for f in r["fields"]:
                n = "{}_{}".format(r["name"], f["name"]).lower() if f.get("name") else r["name"].lower()
                if port in (n, n + "_wd", n + "_we", n + "_q"):
                    return r["name"], int(f["bits"].split(":")[-1]), f.get("access", r["access"])
        raise Wrong("找不到字段 " + port)

    def can_set(self, k, p):
        return all(w.src and w.src.startswith(str(self.file) + ".") for w in self.c.conn[k, p])

    def put(self, *what):
        """what：(块, 端口, 值)。值是什么，就让那个端口是什么：写寄存器或者动引脚。写死的常数不动"""
        touched = []
        for k, p, v in what:
            at = 0
            for w in self.c.conn[k, p]:
                part = v >> at & (1 << w.width) - 1
                at += w.width
                if w.invert:
                    part ^= (1 << w.width) - 1
                if w.src is None:
                    continue
                if w.src in self.pin:
                    self.set(**{w.src: part})
                elif self.file and w.src.startswith(self.file + "."):
                    r, lo, _ = self.field(w.src.split(".")[1])
                    mask = ((1 << w.width) - 1) << (lo + w.lo)
                    self.shadow[r] = self.shadow[r] & ~mask | part << (lo + w.lo)
                    if r not in touched:
                        touched.append(r)
        for r in touched:
            self.write(self.regs[r]["addr"], self.shadow[r])
            for f in self.regs[r]["fields"]:
                if f.get("access", self.regs[r]["access"]) == "pulse":
                    hi, lo = (f["bits"].split(":") * 2)[:2]
                    self.shadow[r] &= ~(((1 << int(hi) - int(lo) + 1) - 1) << int(lo))
        return self

    def get(self, k, out):
        """主控读某块的输出：从只读字段里拼出来"""
        src, res, have = k + "." + out, 0, 0
        for (b, p), wires in self.c.conn.items():
            if b != self.file or p in ("raddr", "we", "waddr", "wdata"):
                continue
            at = 0
            for w in wires:
                if w.src == src:
                    r, lo, _ = self.field(p)
                    v = self.read(self.regs[r]["addr"]) >> (lo + at) & (1 << w.width) - 1
                    res |= v << w.lo
                    have |= ((1 << w.width) - 1) << w.lo
                at += w.width
        that(have == (1 << self.c.width[src]) - 1, "主控读不到 {} 的全部位".format(src))
        return res

    def back(self, k, p, i=0):
        """某块的输入来自哪个引脚：穿过滤波往回找 → (引脚, 取反)"""
        flat = [(w, b) for w in self.c.conn[k, p] for b in range(w.width)]
        w, b = flat[i]
        if w.src in self.pin:
            return w.src, w.invert
        that(w.src and w.src.endswith(".q"), "{}.{} 不是从引脚来的".format(k, p))
        pin, inv = self.back(w.src.split(".")[0], "d", w.lo + b)
        return pin, inv ^ w.invert

    def fwd(self, k, out, i=0):
        """某块的输出到了哪个引脚：可以穿过故障封锁"""
        for n, ws in self.c.outs.items():
            if len(ws) == 1 and ws[0].src == k + "." + out and ws[0].lo == i:
                return n
        for (b, p), ws in self.c.conn.items():
            at = 0
            for w in ws:
                if w.src == k + "." + out and w.lo <= i < w.lo + w.width and self.c.blocks[b].TYPE == "fault_lock" and p == "d":
                    return self.fwd(b, "q", at + i - w.lo)
                at += w.width
        raise Wrong("{}.{} 没有接到引脚".format(k, out))

    def all_irq(self):
        for k, b in self.c.blocks.items():
            if b.TYPE == "irq":
                self.put((k, "mask", (1 << b.p["ways"]) - 1))
                self.put((k, "clr", (1 << b.p["ways"]) - 1)).put((k, "clr", 0))
        return self

    def others(self, known):
        return [n for n in self.c.outs if n not in known]


def _pins(rig, q):
    (a, _), (b, _) = rig.back(q, "a"), rig.back(q, "b")
    that(a != b, "A、B 接到了同一个引脚")
    return a, b


def quad(rig, q, c, bits, times):
    that(rig.p(q, "times") == times, "该 {} 倍频".format(times))
    that(rig.p(c, "bits") == bits, "计数该是 {} 位".format(bits))
    that(rig.c.conn[c, "step"][0].src == q + ".step" and rig.c.conn[c, "up"][0].src == q + ".up", "计数没接到这一路解码")
    rig.put((q, "en", 1))
    return _pins(rig, q)


def signed(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


def q1(rig):
    (s,) = rig.of("step_pulse", 1)
    step, dir_ = rig.fwd(s, "step"), rig.fwd(s, "dir")
    bus = [rig.fwd(k, "miso") for k in rig.of("spi_slave", 1)]
    for p in ("count", "dir_in", "high", "low", "start"):
        that(rig.can_set(s, p), "主控设不了 {}".format(p))
    rig.all_irq()
    wide, dirs = [], []
    for count, high, low, way in ((5, 60, 80, 1), (3, 90, 70, 0)):
        rig.put((s, "count", count), (s, "high", high), (s, "low", low), (s, "setup", 20), (s, "dir_in", way))
        since = len(rig.outs)
        rig.put((s, "start", 1)).tick(3000)
        that(rig.rises(step, since) == count, "要 {} 个脉冲，出了 {} 个".format(count, rig.rises(step, since)))
        wide.append((rig.widths(step, 1, since)[0], rig.widths(step, 0, since)[0]))
        dirs.append(rig.out[dir_])
        if count == 5:
            v = [o[step] for o in rig.outs]
            last = max(i for i in range(since, len(v)) if v[i])
            told = [n for n in rig.others([step, dir_, *bus]) if len({o[n] for o in rig.outs[since:last]}) == 1
                    and any(o[n] != rig.outs[since][n] for o in rig.outs[last:])]  # fmt: skip
            that(told, "发完没有给中断，或者没发完就给了")
    that(dirs[0] != dirs[1], "方向设了没用")
    that(wide[1][0] - wide[0][0] == 30 and wide[0][1] - wide[1][1] == 10, "高低电平时间和设的不一样：{}".format(wide))


def q2(rig):
    (bus,) = rig.of("i2c_slave", 1)
    that(rig.p(bus, "address") == 0x40 and rig._i2c(0, None, 0x41) is None, "地址该是 0x40")
    qs = rig.of("quad_decode", 2)
    cs = [next(c for c in rig.of("counter", 2) if rig.c.conn[c, "step"][0].src == q + ".step") for q in qs]
    pins = [quad(rig, q, c, 24, 4) for q, c in zip(qs, cs, strict=True)]
    that(len({x for p in pins for x in p}) == 4, "两路编码器该有 4 个不同的引脚")
    rig.turn(*pins[0], 37).turn(*pins[1], -9)
    x, y = (signed(rig.get(c, "q"), 24) for c in cs)
    that(abs(x) == 37 and abs(y) == 9 and x * y < 0, "转了 37 和 -9，读到 {} 和 {}".format(x, y))
    for c in cs:
        rig.put((c, "clear", 1)).put((c, "clear", 0))
        that(rig.get(c, "q") == 0, "清零没用")
    rig.turn(*pins[1], 4)
    that(abs(signed(rig.get(cs[1], "q"), 24)) == 4, "清零以后不接着数了")


def pwm(rig, pairs, bits):
    (k,) = rig.of("pwm_center", 1)
    that(rig.p(k, "pairs") == pairs and rig.p(k, "bits") == bits, "该是 {} 对、{} 位".format(pairs, bits))
    that(rig.can_set(k, "duty") and rig.can_set(k, "dead"), "占空比和死区要主控能设")
    hi, lo = ([rig.fwd(k, x, i) for i in range(pairs)] for x in ("hi", "lo"))
    that(len({*hi, *lo}) == 2 * pairs, "上下管该有 {} 个不同的引脚".format(2 * pairs))
    top = 200 if rig.can_set(k, "top") else rig.c.conn[k, "top"][0].value

    def look(duties, dead):
        rig.put((k, "en", 1), (k, "top", top), (k, "dead", dead), (k, "duty", sum(d << bits * i for i, d in enumerate(duties))))
        rig.tick(4 * top)
        since = len(rig.outs)
        rig.tick(9 * top)
        that(not any(o[h] and o[x] for o in rig.outs for h, x in zip(hi, lo, strict=True)), "上下管同时导通了")
        return [(rig.widths(h, 1, since)[0], rig.widths(x, 1, since)[0]) for h, x in zip(hi, lo, strict=True)]

    duties = [60 + 15 * i for i in range(pairs)]
    a, b, c = look(duties, 5), look([d + 20 for d in duties], 5), look(duties, 15)
    for i in range(pairs):
        that(b[i][0] - a[i][0] == 40, "占空比加 20，上管该宽 40 拍，实际 {}".format(b[i][0] - a[i][0]))
        that(sum(a[i]) - sum(c[i]) == 20, "死区加 10 拍，两处该一共少 20 拍，实际 {}".format(sum(a[i]) - sum(c[i])))
    that(len(set(a)) == pairs, "几路占空比混在一起了")
    (f,) = rig.of("fault_lock", 1)
    pin, inv = rig.back(f, "fault")
    that(rig.can_set(f, "clear"), "故障要主控能清")
    rig.all_irq()
    since = len(rig.outs)
    rig.set(**{pin: 1 ^ inv}).tick(100)
    off = lambda: not any(rig.out[x] for x in hi + lo)  # noqa: E731
    that(off(), "故障来了没有封锁")
    rig.set(**{pin: inv}).tick(5 * top)
    that(off(), "故障走了、没清就自己恢复了")
    told = [n for n in rig.others(hi + lo) if rig.outs[since][n] != rig.out[n]]
    rig.put((f, "clear", 1)).put((f, "clear", 0)).put((k, "en", 1))
    since = len(rig.outs)
    rig.tick(6 * top)
    that(rig.rises(hi[0], since) > 0, "清除以后没有恢复")
    return told, inv


def q3(rig):
    that(rig.p(rig.of("spi_slave", 1)[0], "mode") == 3, "该是 SPI 模式 3")
    pwm(rig, 1, 8)


def frames(rig, u, div, gap):
    """串口上的字节按停顿分成一帧帧 → [(第几拍开始, [字节])]"""
    pin = rig.fwd(u, "tx")
    v, n = [o[pin] for o in rig.outs], 10 + (rig.p(u, "parity") != "none")
    that(rig.c.conn[u, "div"][0].value == div, "波特率不对：div 该是 {}".format(div))
    out, k, last = [], 1, -gap
    while k + n * div < len(v):
        if v[k] or not v[k - 1]:
            k += 1
            continue
        b = [v[k + div // 2 + div * i] for i in range(n)]
        that(not b[0] and b[-1] and (n == 10 or sum(b[1:10]) % 2 == 0), "串口格式不对")
        if k - last > gap:
            out.append((k, []))
        out[-1][1].append(sum(x << i for i, x in enumerate(b[1:9])))
        last = k
        k += n * div - div // 2
    return out


def has(frame, v, size):
    b = list(v.to_bytes(size, "big"))
    return any(frame[i : i + size] in (b, b[::-1]) for i in range(len(frame)))


def beat(rig, pins, clocks):
    """几路脉冲一起来。pins：{引脚: 周期}"""
    for t in range(clocks):
        rig.set(**{p: t % n < n // 2 for p, n in pins.items()}).tick()


def q4(rig):
    caps = rig.of("capture", 2)
    (u,) = rig.of("uart", 1)
    that(all(rig.p(k, "bits") == 24 for k in caps) and rig.p(u, "parity") == "even", "该是 24 位、偶校验")
    pins = [rig.back(k, "sig")[0] for k in caps]
    that(len(set(pins)) == 2, "两路脉冲该有两个引脚")
    beat(rig, dict(zip(pins, (1000, 70001), strict=True)), 1_040_000)
    f = frames(rig, u, 434, 20000)
    that(len(f) == 2 and abs(f[1][0] - f[0][0] - 500000) < 5, "该每 500000 拍一帧，实际 {}".format([x[0] for x in f]))
    that(has(f[1][1], 1000, 3) and has(f[1][1], 70001, 3), "帧里没有两路的周期：{}".format(f[1][1]))


def q5(rig):
    (bus,) = rig.of("i2c_slave", 1)
    (s,) = rig.of("ssi_master", 1)
    that(rig.p(bus, "address") == 0x22 and rig._i2c(0, None, 0x23) is None, "地址该是 0x22")
    that(rig.p(s, "bits") == 24, "该是 24 位")
    rig.c.blocks[s].p, keep = dict(rig.c.blocks[s].p, code="binary"), rig.c.blocks[s].p  # 外面的编码器是二进制的
    rig.encoder(s, 0xABCDE1)
    rig.c.blocks[s].p = keep
    sck, seen = rig.fwd(s, "sck"), []
    for v in (0xABCDE1, 0x123456):
        rig.encoder(s, v)
        for _ in range(30):
            rig.tick(5000)
            if rig.get(s, "q") == v:
                break
        seen.append(rig.get(s, "q"))
    that(seen == [0xABCDE1, 0x123456], "读到的不是编码器的值：{}".format([hex(x) for x in seen]))
    that(set(rig.widths(sck, 0)) == {50}, "编码器时钟该是 500 kHz")


def lost(rig, a, b, bus):
    """两相同时变：丢步 → 哪些引脚有反应"""
    rig.all_irq().tick(100)
    since = len(rig.outs)
    rig.set(**{a: 1 - rig.pin[a], b: 1 - rig.pin[b]}).tick(300)
    return [n for n in rig.others(bus) if any(o[n] != rig.outs[since][n] for o in rig.outs[since:])]


def q6(rig):
    (bus,) = rig.of("spi_slave", 1)
    (q,), (c,) = rig.of("quad_decode", 1), rig.of("counter", 1)
    that(rig.p(bus, "mode") == 0 and rig.p(c, "at_end") == "stop", "该是 SPI 模式 0、数到头停住")
    a, b = quad(rig, q, c, 16, 2)
    miso = [rig.fwd(bus, "miso")]
    rig.all_irq().tick(100)
    since, way = len(rig.outs), 1
    rig.turn(a, b, 40)
    if rig.get(c, "q") == 0:  # 正方向是哪边，需求没说
        way = -1
        rig.turn(a, b, -80)
    n = rig.get(c, "q")
    that(n == (20 if way == 1 else 40), "2 倍频，该数到 {}，实际 {}".format(20 if way == 1 else 40, n))
    rig.turn(a, b, -120 * way)
    that(rig.get(c, "q") == 0, "数到 0 该停住，实际 {}".format(rig.get(c, "q")))
    quiet = {x for x in rig.others(miso) if len({o[x] for o in rig.outs[since:]}) == 1}
    that(quiet & set(lost(rig, a, b, miso)), "丢步没有给中断，或者没丢步也给")


def old_a(rig):
    (bus,) = rig.of("spi_slave", 1)
    (q,), (c,) = rig.of("quad_decode", 1), rig.of("counter", 1)
    that(rig.p(bus, "mode") == 0, "该是 SPI 模式 0")
    a, b = quad(rig, q, c, 32, 4)
    z, inv = rig.back(q, "z")
    rig.turn(a, b, 25)
    that(abs(signed(rig.get(c, "q"), 32)) == 25, "转 25 个边沿，读到 {}".format(rig.get(c, "q")))
    rig.put((q, "clear_on_index", 1)).set(**{z: 1 ^ inv}).tick(300).set(**{z: inv}).tick(300)
    rig.turn(a, b, 1).turn(a, b, -1)
    that(abs(signed(rig.get(c, "q"), 32)) <= 1, "Z 相来了没有清零")
    that(lost(rig, a, b, [rig.fwd(bus, "miso")]), "丢步没有给中断")


def old_b(rig):
    that(rig.p(rig.of("spi_slave", 1)[0], "mode") == 0, "该是 SPI 模式 0")
    told, inv = pwm(rig, 3, 10)
    that(inv, "故障信号该是低有效")
    that(told, "故障时没有给中断")


def old_c(rig):
    (s,), (cap,), (u,) = rig.of("ssi_master", 1), rig.of("capture", 1), rig.of("uart", 1)
    that((rig.p(s, "bits"), rig.p(s, "code"), rig.p(cap, "bits"), rig.p(u, "parity")) == (16, "gray", 24, "none"), "位数、编码或校验不对")
    rig.encoder(s, 0xBEE7)
    beat(rig, {rig.back(cap, "sig")[0]: 777}, 26000)
    f = frames(rig, u, 50, 1000)
    that(len(f) >= 4 and abs(f[3][0] - f[2][0] - 5000) < 3, "该每 5000 拍一帧")
    that(has(f[3][1], 0xBEE7, 2) and has(f[3][1], 777, 3), "帧里没有角度和周期：{}".format(f[3][1]))
    that(set(rig.widths(rig.fwd(s, "sck"), 0)) == {25}, "编码器时钟该是 1 MHz")


CASES = {1: q1, 2: q2, 3: q3, 4: q4, 5: q5, 6: q6, "A": old_a, "B": old_b, "C": old_c}


def judge(n, chip):
    """→ None（功能对），或者哪里不对"""
    from . import behaviour2  # 第二份考卷的，键是 P1–P6

    try:
        {**CASES, **behaviour2.CASES}[n](Rig(chip))
    except (Wrong, ValueError, KeyError, StopIteration, IndexError) as e:
        return str(e) or type(e).__name__
    return None
