# -*- coding: utf-8 -*-
"""把芯片接到一张“桌子”上动起来：主控读写寄存器、转编码器、给脉冲、收串口。用参考模型，一拍一拍走。

引脚怎么用是从接线看出来的（哪个引脚接了 spi_slave 的 sclk，哪个就是 SPI 时钟），所以不管引脚叫什么名字都能用。
AI 交的演示（demo）、考试的功能用例、确认页的波形都用它。"""

from .chip import Machine

HALF = 6  # 主控的总线半周期，几拍


class LiveError(ValueError):
    pass


class Live:
    def __init__(self, chip):
        self.c, self.m = chip, Machine(chip)
        self.pin = dict.fromkeys(chip.pins_in, 0)
        self.words, self.outs = [], []  # 走过的每一拍，留着给代码重放、画波形
        self.role = {}  # (块, 端口) → (引脚, 是否取反)
        for (k, p), wires in chip.conn.items():
            if len(wires) == 1 and wires[0].src in self.pin:
                self.role[k, p] = (wires[0].src, wires[0].invert)
            for w in wires:
                if w.src in self.pin and w.invert:
                    self.pin[w.src] = 1  # 低有效的引脚，平时是高
        self.sensors = []  # 接在外面的 SSI 编码器
        self.pull = None  # I²C 数据线：主控放不放开
        self.bus = None
        for k, b in chip.blocks.items():
            if b.TYPE == "spi_slave":
                self._rest(k, "cs_n", 1)
                self._rest(k, "sclk", b.p["mode"] >> 1)
                self.bus = self.bus or k
            elif b.TYPE == "i2c_slave":
                self._rest(k, "scl", 1)
                self._rest(k, "sda", 1)
                self.bus = self.bus or k
            elif b.TYPE == "uart" and (k, "rx") in self.role:
                self._rest(k, "rx", 1)
        self.out = {}
        self.tick(3, rst=0)
        self.tick(12)

    def _rest(self, k, p, v):
        if (k, p) in self.role:
            n, inv = self.role[k, p]
            self.pin[n] = v ^ inv

    def _drive(self, k, p, v):
        n, inv = self.role[k, p]
        self.pin[n] = int(v) ^ inv

    def _output(self, src):
        """哪个输出引脚来自这个信号 → (引脚, 取反)"""
        for n, w in self.c.outs.items():
            if len(w) == 1 and w[0].src == src:
                return n, w[0].invert
        raise LiveError("{} 没有接到输出引脚".format(src))

    def tick(self, n=1, rst=1):
        for _ in range(n):
            for s in self.sensors:
                s.move(self)
            w = dict(self.pin)
            w[self.c.rst] = rst if self.c.rst_low else 1 - rst
            self.out = self.m.tick(w)
            self.words.append(w)
            self.outs.append(self.out)
        return self

    def set(self, **pins):
        for n, v in pins.items():
            if n not in self.pin:
                raise LiveError("没有 {} 这个输入引脚".format(n))
            self.pin[n] = int(bool(v))
        return self

    # ---------------------------------------------------------------- 主控读写
    def _bits(self):
        if self.bus is None:
            raise LiveError("这颗芯片没有 SPI 或 I²C，主控读写不了")
        return self.c.blocks[self.bus].p["data_bits"]

    def _spi(self, cmd, data):
        k, b = self.bus, self.c.blocks[self.bus]
        n, mode = b.p["data_bits"], b.p["mode"]
        rest, late = mode >> 1, mode & 1
        miso, inv = self._output(k + ".miso")
        word, got = cmd << n | data, 0
        self._drive(k, "cs_n", 0)
        self.tick(HALF)
        for i in range(7 + n, -1, -1):
            if not late:
                self._drive(k, "mosi", word >> i & 1)
                self.tick(HALF)
                got = got << 1 | self.out[miso] ^ inv
                self._drive(k, "sclk", rest ^ 1)
                self.tick(HALF)
                self._drive(k, "sclk", rest)
            else:
                self._drive(k, "sclk", rest ^ 1)
                self._drive(k, "mosi", word >> i & 1)
                self.tick(HALF)
                got = got << 1 | self.out[miso] ^ inv
                self._drive(k, "sclk", rest)
                self.tick(HALF)
        self.tick(HALF)
        self._drive(k, "cs_n", 1)
        self.tick(2 * HALF)
        return got & (1 << n) - 1

    def _line(self, scl, sda):
        """I²C 数据线是“线与”：主控放开（1）而芯片拉低，线上就是 0。每一拍都看芯片拉没拉"""
        k = self.bus
        low, inv = self._output(k + ".sda_low")
        for _ in range(HALF):
            self._drive(k, "scl", scl)
            self._drive(k, "sda", sda and not (self.out[low] ^ inv))
            self.tick()
        return int(sda and not (self.out[low] ^ inv))

    def _byte(self, v):
        """主控发一个字节 → 芯片应没应答"""
        for i in range(7, -1, -1):
            self._line(0, v >> i & 1)
            self._line(1, v >> i & 1)
        self._line(0, 1)
        return self._line(1, 1) == 0

    def _i2c(self, addr, data=None, slave=None):
        b = self.c.blocks[self.bus]
        n = b.p["data_bits"] // 8
        who = b.p["address"] if slave is None else slave
        self._line(1, 1)
        self._line(1, 0)
        ok = self._byte(who << 1) and self._byte(addr)
        got = 0
        if ok and data is not None:
            for i in range(n - 1, -1, -1):
                ok = self._byte(data >> 8 * i & 255) and ok
        elif ok:
            self._line(0, 1)
            self._line(1, 1)
            self._line(1, 0)
            ok = self._byte(who << 1 | 1)
            for i in range(n):
                for _ in range(8):
                    self._line(0, 1)
                    got = got << 1 | self._line(1, 1)
                last = int(i == n - 1)
                self._line(0, last)
                self._line(1, last)
        self._line(0, 0)
        self._line(1, 0)
        self._line(1, 1)
        self.tick(2 * HALF)
        return got if ok else None

    def write(self, addr, data):
        n = self._bits()
        if not 0 <= data < 1 << n:
            raise LiveError("{} 放不进 {} 位的寄存器".format(data, n))
        if self.c.blocks[self.bus].TYPE == "spi_slave":
            self._spi(0x80 | addr, data)
        elif self._i2c(addr, data) is None:
            raise LiveError("I²C 没有应答")
        return self

    def read(self, addr):
        self._bits()
        if self.c.blocks[self.bus].TYPE == "spi_slave":
            return self._spi(addr, 0)
        got = self._i2c(addr)
        if got is None:
            raise LiveError("I²C 没有应答")
        return got

    # ---------------------------------------------------------------- 外面的东西
    def turn(self, a, b, edges, clocks=40):
        """转编码器：edges 是走几个边沿，正的是 A 超前 B，负的反着转"""
        ring = [(0, 0), (1, 0), (1, 1), (0, 1)]
        at = ring.index((self.pin[a], self.pin[b]))
        for _ in range(abs(edges)):
            at = (at + (1 if edges > 0 else -1)) % 4
            self.set(**{a: ring[at][0], b: ring[at][1]}).tick(clocks)
        return self

    def pulses(self, pin, count, high, low):
        for _ in range(count):
            self.set(**{pin: 1}).tick(high)
            self.set(**{pin: 0}).tick(low)
        return self

    def encoder(self, block, value):
        """给 ssi_master 接一个绝对值编码器（或者改它的读数）"""
        for s in self.sensors:
            if s.block == block:
                s.value = value
                return self
        self.sensors.append(Ssi(self, block, value))
        return self

    def rises(self, pin, since=0):
        v = [o[pin] for o in self.outs[since:]]
        return sum(1 for x, y in zip(v, v[1:], strict=False) if y and not x)

    def widths(self, pin, level=1, since=0):
        """这个输出引脚一段段多长（去掉头尾不完整的）"""
        v, res, n = [o[pin] for o in self.outs[since:]], [], None
        for x, y in zip(v, v[1:], strict=False):
            if y == level and x != level:
                n = 0
            if y != level and x == level and n is not None:
                res.append(n + 1)
                n = None
            elif n is not None and x == level:
                n += 1
        return res

    def serial(self, block, div, since=0):
        """从串口线上按位收字节 → [字节]；格式不对就报错"""
        p = self.c.blocks[block].p
        pin, inv = self._output(block + ".tx")
        v = [o[pin] ^ inv for o in self.outs[since:]]
        odd, k, got = p["parity"], 1, []
        n = 9 + (odd != "none")
        while k < len(v):
            if v[k] or not v[k - 1]:
                k += 1
                continue
            at = [k + div // 2 + div * i for i in range(n + 1)]
            if at[-1] >= len(v):
                break
            b = [v[i] for i in at]
            if b[0] or not b[-1] or (odd != "none" and sum(b[1:10]) % 2 != (odd == "odd")):
                raise LiveError("串口上第 {} 个字节格式不对".format(len(got) + 1))
            got.append(sum(x << i for i, x in enumerate(b[1:9])))
            k = at[-1]
        return got


class Ssi:
    """绝对值编码器：时钟平时是高；每个上升沿换下一位，高位在前；停够久了回到开头"""

    def __init__(self, live, block, value):
        self.block, self.value = block, value
        p = live.c.blocks[block].p
        self.bits, self.gray = p["bits"], p["code"] == "gray"
        self.clock = live._output(block + ".sck")
        self.last, self.sent, self.quiet, self.low, self.word = 1, 0, 0, 0, 0

    def move(self, live):
        pin, inv = self.clock
        now = live.out.get(pin, 1 ^ inv) ^ inv
        if now and not self.last:
            self.low = self.quiet + 1  # 时钟低了多久，就是半周期
        self.quiet = 0 if now != self.last else self.quiet + 1
        if self.last and not now and self.sent == 0:
            self.word = self.value ^ (self.value >> 1 if self.gray else 0)
        if now and not self.last:
            self.sent += 1
            if self.sent <= self.bits:
                live._drive(self.block, "sdi", self.word >> (self.bits - self.sent) & 1)
        if now and self.quiet > 2 * self.low + 4:
            self.sent = 0  # 停得比一个半周期久得多：这一次读完了（半路接上来的也这样对齐）
        self.last = now
