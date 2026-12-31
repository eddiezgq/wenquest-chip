# -*- coding: utf-8 -*-
"""传感器串口芯片的用例。编码器自己也模拟出来：每个时钟上升沿换下一位，格雷码，高位在前"""

import os

from wqchip.chip import Chip
from wqchip.schema import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = {"平常": ([0x0000, 0x1234, 0xFFFF, 0x8001], 700), "没有转速脉冲": ([0xA5A5, 0x5A5A], 0), "脉冲带毛刺": ([0x0F0F, 0xF0F0], 333)}


def cases():
    chip = Chip(D.load(HERE))
    out = {}
    for name, (angles, period) in CASES.items():
        n = 5000 * (len(angles) + 1) + 500
        w = [{"rst_n": int(k > 3), "ssi_data": 1, "pulse": 0} for k in range(n)]
        if period:
            for k in range(n):
                w[k]["pulse"] = int(k % period < period // 2)
                if name == "脉冲带毛刺" and k % 97 < 6:
                    w[k]["pulse"] ^= 1
        clock = [x["ssi_clk"] for x in chip.run(w)]  # 时钟和数据无关，先跑一遍拿到时钟，再把数据填上
        rises = [k for k in range(1, n) if clock[k] and not clock[k - 1]]
        for j, k in enumerate(rises):
            angle = angles[min(j // 16, len(angles) - 1)]
            bit = (angle ^ angle >> 1) >> (15 - j % 16) & 1
            for m in range(k + 1, rises[j + 1] + 1 if j + 1 < len(rises) else n):
                w[m]["ssi_data"] = bit
        out[name] = w
    return out
