# -*- coding: utf-8 -*-
"""写用例用的小工具：按引脚名一拍一拍地给激励，会发 SPI、I²C、串口。用例写在各设计目录的 cases.py"""


class Bench:
    def __init__(self, rest, reset="rst_n"):
        """rest：每个输入引脚平时的值（不含时钟）"""
        self.pin, self.rst, self.w = dict(rest), reset, []
        self.reads = []  # [(第一位数据被主机采到的拍, 半周期, 位数)]

    def idle(self, n=1, **kw):
        """保持 n 拍；kw 里的引脚从现在起换成新值"""
        self.pin.update(kw)
        self.w += [dict(self.pin) for _ in range(n)]
        return self

    def reset(self, n=3):
        self.idle(n, **{self.rst: 0})
        return self.idle(6, **{self.rst: 1})

    def spi(self, cmd, data=0, bits=16, half=5):
        """模式 0 的一帧：8 位命令加数据，高位在前"""
        self.idle(half, cs_n=0)
        start = len(self.w)
        word = cmd << bits | data
        for i in range(8 + bits - 1, -1, -1):
            self.idle(half, sclk=0, mosi=word >> i & 1)
            self.idle(half, sclk=1)
        self.idle(half, sclk=0)
        self.idle(2 * half, cs_n=1)
        return start

    def write(self, addr, data, bits=16):
        self.spi(0x80 | addr, data, bits)
        return self

    def read(self, addr, bits=16, half=5):
        self.reads.append((self.spi(addr, 0, bits, half) + 16 * half + half - 1, half, bits))
        return self


def spi_values(bench, outs, pin="miso"):
    """用例里每次 SPI 读，主机收到的数"""
    got = []
    for at, half, bits in bench.reads:
        v = 0
        for i in range(bits):
            v = v << 1 | outs[at + 2 * half * i][pin]
        got.append(v)
    return got
