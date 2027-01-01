# -*- coding: utf-8 -*-
"""第二份考卷第 1–6 题的功能用例。写法同 behaviour.py：只看接线和引脚，不管 AI 起什么名字、分几块做。"""

from .behaviour import that


def p1(rig):
    (bus,) = rig.of("i2c_slave", 1)
    that(rig.p(bus, "address") == 0x31 and rig._i2c(0, None, 0x32) is None, "地址该是 0x31")
    ways = [(k, i) for k in rig.of("pwm_center") for i in range(rig.p(k, "pairs"))]  # 一块两对，或者两块各一对，都行
    that(len(ways) == 2 and all(rig.p(k, "bits") == 9 for k, _ in ways), "该是两对、9 位")
    that(all(rig.can_set(k, "duty") and rig.can_set(k, "dead") for k, _ in ways), "占空比和死区要主控能设")
    hi, lo = ([rig.fwd(k, x, i) for k, i in ways] for x in ("hi", "lo"))
    that(len({*hi, *lo}) == 4, "上下管该有 4 个不同的引脚")
    ks = sorted({k for k, _ in ways})

    def look(duty, dead):
        for k in ks:
            word = sum(d << 9 * i for d, (x, i) in zip(duty, ways, strict=True) if x == k)
            rig.put((k, "top", 200), (k, "dead", dead), (k, "duty", word), (k, "en", 1))
        rig.tick(6000)
        since = len(rig.outs)
        rig.tick(6000)
        that(not any(o[h] and o[x] for o in rig.outs for h, x in zip(hi, lo, strict=True)), "上下管同时导通了")
        return [(rig.widths(h, 1, since)[0], rig.widths(x, 1, since)[0]) for h, x in zip(hi, lo, strict=True)]

    a, b, c = look((60, 75), 5), look((80, 75), 5), look((60, 75), 15)
    that(b[0][0] - a[0][0] == 40 and b[1] == a[1], "只改第一路的占空比，变的不只是它，或者没变：{} → {}".format(a, b))
    that(all(sum(x) - sum(y) == 20 for x, y in zip(a, c, strict=True)), "死区设了没用")
    faults = [(f, i) for f in rig.of("fault_lock") for i in range(rig.p(f, "ways"))]
    pins = [rig.back(f, "fault", i) for f, i in faults]
    that(len({p for p, _ in pins}) == 2, "该有两个不同的故障引脚")

    def off():
        return not any(rig.out[x] for x in hi + lo)

    for pin, inv in dict(pins).items():
        rig.set(**{pin: 1 ^ inv}).tick(600)
        that(off(), "{} 来了没有全部封锁".format(pin))
        rig.set(**{pin: inv}).tick(3000)
        that(off(), "{} 走了、没清就自己恢复了".format(pin))
        for f in {f for f, _ in faults}:
            that(rig.can_set(f, "clear"), "故障要主控能清")
            rig.put((f, "clear", 1)).put((f, "clear", 0))
        for k in ks:
            rig.put((k, "en", 1))
        since = len(rig.outs)
        rig.tick(6000)
        that(all(rig.rises(h, since) for h in hi), "清除以后没有恢复")


def p2(rig):
    (bus,), (s,) = rig.of("spi_slave", 1), rig.of("ssi_master", 1)
    that(rig.p(bus, "mode") == 2, "该是 SPI 模式 2")
    that((rig.p(s, "bits"), rig.p(s, "code")) == (13, "gray"), "该是 13 位格雷码")
    sck, seen = rig.fwd(s, "sck"), []
    for v in (0x1ABC, 0x0F0F):
        rig.encoder(s, v)
        for _ in range(30):
            rig.tick(5000)
            if rig.get(s, "q") == v:
                break
        seen.append(rig.get(s, "q"))
    that(seen == [0x1ABC, 0x0F0F], "读到的不是编码器的值：{}".format([hex(x) for x in seen]))
    that(set(rig.widths(sck, 0)) == {100}, "编码器时钟该是 250 kHz")


def p3(rig):
    that(rig.p(rig.of("spi_slave", 1)[0], "mode") == 1, "该是 SPI 模式 1")
    caps = rig.of("capture", 4)
    that(all(rig.p(k, "bits") == 20 for k in caps), "该是 20 位")
    for k in caps:
        rig.put((k, "en", 1))
    want = dict(zip([rig.back(k, "sig")[0] for k in caps], (300, 500, 700, 1100), strict=True))
    that(len(want) == 4, "四路脉冲该有 4 个不同的引脚")
    for t in range(6000):
        rig.set(**{p: t % n < n // 2 for p, n in want.items()}).tick()
    got = [rig.get(k, "period") for k in caps]
    that(got == list(want.values()), "四路周期该是 300、500、700、1100，读到 {}".format(got))


def odd_frames(rig, u, div, gap):
    """奇校验的串口：按停顿分帧 → [(第几拍开始, [字节])]"""
    pin = rig.fwd(u, "tx")
    v, out, k, last = [o[pin] for o in rig.outs], [], 1, -gap
    while k + 11 * div < len(v):
        if v[k] or not v[k - 1]:
            k += 1
            continue
        b = [v[k + div // 2 + div * i] for i in range(11)]
        that(not b[0] and b[10] and sum(b[1:10]) % 2 == 1, "串口格式不对")
        if k - last > gap:
            out.append((k, []))
        out[-1][1].append(sum(x << i for i, x in enumerate(b[1:9])))
        last, k = k, k + 10 * div + div // 2
    return out


def p4(rig):
    (q,), (c,), (u,) = rig.of("quad_decode", 1), rig.of("counter", 1), rig.of("uart", 1)
    that((rig.p(q, "times"), rig.p(c, "bits"), rig.p(u, "parity")) == (1, 16, "odd"), "该是 1 倍频、16 位、奇校验")
    div = rig.c.conn[u, "div"][0].value
    that(div in (5208, 5209), "波特率不对：div 该是 5208，实际 {}".format(div))
    (a, _), (b, _) = rig.back(q, "a"), rig.back(q, "b")
    that(a != b, "A、B 接到了同一个引脚")
    rig.turn(a, b, 160).tick(780_000)
    f = odd_frames(rig, u, div, 11 * div + div)
    that(len(f) >= 2 and abs(f[-1][0] - f[-2][0] - 250_000) < 5, "该每 250000 拍一帧，实际 {}".format([x[0] for x in f]))
    that(all(len(x[1]) == len(f[0][1]) for x in f[:-1]), "每帧长短不一")
    seen = f[-2][1]
    words = {x for i in range(len(seen) - 1) for x in (seen[i] << 8 | seen[i + 1], seen[i + 1] << 8 | seen[i])}
    that(words & {40, 65536 - 40}, "转了 160 个边沿，1 倍频该是 40，帧里是 {}".format(seen))


def p5(rig):
    (bus,) = rig.of("i2c_slave", 1)
    that(rig.p(bus, "address") == 0x51 and rig._i2c(0, None, 0x52) is None, "地址该是 0x51")
    axes = rig.of("step_pulse", 2)
    that(all(rig.can_set(s, p) for s in axes for p in ("count", "dir_in", "start", "stop")), "每轴的个数、方向、启动、叫停都要主控能设")
    steps, dirs = [rig.fwd(s, "step") for s in axes], [rig.fwd(s, "dir") for s in axes]
    that(len({*steps, *dirs}) == 4, "两轴该有 4 个不同的引脚")
    for s in axes:
        rig.put((s, "high", 60), (s, "low", 60), (s, "setup", 20))

    def go(counts, ways):
        for s, n, w in zip(axes, counts, ways, strict=True):
            rig.put((s, "count", n), (s, "dir_in", w))
        since = len(rig.outs)
        for s in axes:
            rig.put((s, "start", 1)).put((s, "start", 0))
        return since

    def sent(since):
        return [rig.rises(x, since) for x in steps]

    seen = []
    for counts, ways in (((5, 3), (1, 0)), ((2, 4), (0, 1))):
        since = go(counts, ways)
        rig.tick(8000)
        that(sent(since) == list(counts), "两轴该发 {}，实际 {}".format(counts, sent(since)))
        seen.append([rig.out[x] for x in dirs])
    that(all(x != y for x, y in zip(*seen, strict=True)) and seen[0][0] != seen[0][1], "方向设了没用，或者两轴连在一起")
    since = go((200, 200), (1, 1))
    rig.tick(3000)
    for s in axes:
        rig.put((s, "stop", 1)).put((s, "stop", 0))
    rig.tick(1500)
    n = sent(since)
    rig.tick(6000)
    that(all(0 < x < 200 for x in n) and sent(since) == n, "叫停以后还在发：{} → {}".format(n, sent(since)))


def p6(rig):
    (bus,) = rig.of("spi_slave", 1)
    that(rig.p(bus, "mode") == 0, "该是 SPI 模式 0")
    ways = [(k, i) for k in rig.of("irq") for i in range(rig.p(k, "ways"))]
    pins = [rig.back(k, "evt", i) for k, i in ways]
    that(len(ways) == 8 and len({p for p, _ in pins}) == 8, "8 路开关该有 8 个不同的引脚，各进一路中断")
    that(all(rig.can_set(k, "mask") and rig.can_set(k, "clr") for k, _ in ways), "每路要主控能屏蔽、能清除")
    that(len({k for k, _ in ways}) == 1, "几个中断没有合成一个")
    irq, k = rig.fwd(ways[0][0], "irq"), ways[0][0]
    idle = rig.out[irq]

    def clear():
        rig.put((k, "clr", 255)).put((k, "clr", 0))

    for (_, i), (pin, inv) in zip(ways, pins, strict=True):
        for mask, rings in ((255 ^ 1 << i, False), (1 << i, True)):
            rig.put((k, "mask", mask))
            clear()
            that(rig.out[irq] == idle, "清掉以后中断还在")
            rig.set(**{pin: 1 ^ inv}).tick(600)
            that((rig.out[irq] != idle) == rings, "{} 动作，{}，中断却{}".format(pin, "没屏蔽" if rings else "屏蔽了", "没来" if rings else "来了"))
            that(rig.get(k, "pend") == 1 << i, "主控看不出是 {} 动作".format(pin))
            rig.set(**{pin: inv}).tick(600)


CASES = {"P1": p1, "P2": p2, "P3": p3, "P4": p4, "P5": p5, "P6": p6}
