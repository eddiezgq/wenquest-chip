# -*- coding: utf-8 -*-
"""三相 PWM 芯片的用例"""

import random

from wqchip.stim import Bench

REST = {"rst_n": 1, "sclk": 0, "cs_n": 1, "mosi": 0, "fault_n": 1}
TOP, DEAD, A, B, C, CTRL, FAULT, FILTER, IRQEN, IRQ = 3, 4, 5, 6, 7, 1, 2, 8, 9, 10


def start(top=40, dead=5, duty=(20, 10, 30)):
    b = Bench(REST)
    b.reset()
    b.write(TOP, top).write(DEAD, dead)
    for r, d in zip((A, B, C), duty, strict=True):
        b.write(r, d)
    return b.write(CTRL, 1)


def benches():
    out = {"三相波形": start().idle(400)}

    b = Bench(REST).reset()
    for r in range(12):
        b.read(r)
    out["复位值"] = b.read(0x55)

    b = start()
    for d in (0, 1, 39, 40, 41, 1023, 5):  # 全关、最窄、最宽、全开，运行中改
        b.write(A, d).write(B, 41 - min(d, 41)).idle(170)
    b.write(TOP, 25).idle(130).write(DEAD, 0).idle(130).write(DEAD, 30).idle(200)
    out["运行中改"] = b

    b = start().write(IRQEN, 2)
    for n in (3, 5, 7):  # 滤波 4：不到 5 拍不算
        b.idle(n, fault_n=0).idle(60, fault_n=1)
    b.read(FAULT).read(IRQ).idle(200).idle(12, fault_n=0).write(FAULT, 0x100).read(FAULT)  # 故障还在，清不掉
    b.idle(20, fault_n=1).write(FAULT, 0x100).read(FAULT).write(IRQ, 0x200).read(IRQ).idle(200)
    out["故障封锁"] = b

    b = start().write(IRQEN, 1).idle(200).read(IRQ).write(IRQ, 0x100).idle(200).write(IRQEN, 0).idle(50)
    out["中断"] = b.write(CTRL, 0).write(IRQ, 0x300).read(IRQ).idle(50)

    b = start(duty=(41, 0, 20)).idle(100)
    b.reset(1).idle(50)
    out["中途复位"] = b.write(CTRL, 1).idle(100)

    r = random.Random(3)
    b = start()
    for _ in range(40):
        x = r.random()
        if x < 0.5:
            b.write(r.choice([A, B, C]), r.randint(0, 45))
        elif x < 0.6:
            b.write(r.choice([TOP, DEAD, FILTER]), r.randint(0, 40))
        elif x < 0.75:
            b.idle(r.randint(1, 20), fault_n=0).idle(5, fault_n=1)
        elif x < 0.9:
            b.write(FAULT, 0x100)
        else:
            b.read(r.randint(0, 11))
        b.idle(r.randint(1, 90))
    out["随机"] = b
    return out


def cases():
    return {k: b.w for k, b in benches().items()}
