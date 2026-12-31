# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class SpiSlave(Block):
    TYPE, GROUP = "spi_slave", "comm"
    TITLE = ("SPI 从机", "SPI slave")
    ABOUT = (
        "一帧 = 8 位命令（最高位 1 写 0 读，低 7 位是寄存器地址）+ 数据，高位在前。读到的是命令收完那一拍的快照。"
        "主机的时钟要慢于芯片时钟的八分之一。",
        "One frame is an 8-bit command (top bit 1 = write, 7-bit register address) and then the data, most significant bit first. "
        "A read returns a snapshot taken when the command ends. The SPI clock must be slower than one eighth of the chip clock.",
    )
    PARAMS = {
        "mode": Param(0, 0, 3, zh="SPI 模式 0–3", en="SPI mode 0-3"),
        "data_bits": Param(32, choices=(8, 16, 32), zh="数据位数", en="Data width"),
    }
    SETS = ({"mode": 1, "data_bits": 8}, {"mode": 0, "data_bits": 32}, {"mode": 3, "data_bits": 32})
    PROPS = {
        "p_idle": ("没选中就回到开头", "Not selected means back to the start"),
        "p_quiet": ("没选中时不写寄存器、不出数据", "Not selected means no write and no data out"),
        "p_bits": ("一帧的位数不会数过头", "The bit count never runs past the frame"),
        "p_when": ("只有写命令、位数收满，才写寄存器", "A write happens only for a write command and a full frame"),
        "p_once": ("一帧最多写一次", "At most one write in a frame"),
        "p_snapshot": ("读出去的是命令收完那一拍的值", "A read sends the value of the clock in which the command ended"),
        "p_command": ("命令中途不会变", "The command does not change once received"),
        "c_write": ("能写完一帧", "A write can complete"),
        "c_read": ("能读到最后一位", "A read can reach the last bit"),
    }
    DEPTH = 3
    RESETS = 1500
    EXCUSED = {
        "cnot0 [31] if (cmd[7]) sh <= wdata;": "写命令时移位寄存器的最高位没人用：要写的数取的是低 31 位和刚收到的一位，也不往外送",
        "const1 [5] bits == 6'd39": "少看最高位时，第 7 位也会当成第 39 位；可那时命令还没收满，最高位必是 0，不会写",
    }

    @property
    def COVER(self):
        return 4 * (8 + self.p["data_bits"]) + 10

    def ports(self):
        n = self.p["data_bits"]
        return [
            inp("sclk", 1, "SPI 时钟", "SPI clock"),
            inp("cs_n", 1, "片选，低有效", "Chip select, active low"),
            inp("mosi", 1, "主机发来的数据", "Data from the master"),
            out("miso", 1, "发给主机的数据", "Data to the master"),
            out("raddr", 7, "要读的寄存器", "Register to read"),
            inp("rdata", n, "那个寄存器的值", "Its value"),
            out("we", 1, "写寄存器", "Write a register"),
            out("waddr", 7, "写哪个", "Which one"),
            out("wdata", n, "写什么", "What to write"),
        ]

    def body(self):
        n = self.p["data_bits"]
        rest, swap = (1 if self.p["mode"] >= 2 else 0), self.p["mode"] in (1, 2)
        return """
    reg [1:0] ssck, scs, smo;  // 两级同步
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ssck <= 2'b{rest}{rest}; scs <= 2'b11; smo <= 2'b00; end
        else begin ssck <= {{ssck[0], sclk}}; scs <= {{scs[0], cs_n}}; smo <= {{smo[0], mosi}}; end
    wire rise = ~ssck[1] & ssck[0], fall = ssck[1] & ~ssck[0];
    wire take = {take}, give = {give};  // 模式 {mode}：在哪个沿收、哪个沿换下一位
    wire sel = ~scs[1];
    reg [5:0] bits;            // 已收到几位
    reg [7:0] cmd;
    reg [{m}:0] sh;           // 读：往外移；写：往里移
    wire [7:0] cmd_n = {{cmd[6:0], smo[1]}};
    assign raddr = cmd_n[6:0];
    assign we = sel & take & (bits == 6'd{last}) & cmd[7];
    assign waddr = cmd[6:0];
    assign wdata = {{sh[{k}:0], smo[1]}};
    assign miso = sel & (bits >= 6'd8) & ~cmd[7] & sh[{m}];
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin bits <= 6'd0; cmd <= 8'd0; sh <= {n}'d0; end
        else if (!sel) begin bits <= 6'd0; cmd <= 8'd0; sh <= {n}'d0; end
        else begin
            if (take && bits < 6'd{full}) begin
                bits <= bits + 6'd1;
                if (bits < 6'd8) begin
                    cmd <= cmd_n;
                    if (bits == 6'd7) sh <= cmd_n[7] ? {n}'d0 : rdata;
                end else if (cmd[7]) sh <= wdata;
            end
            if (give && !cmd[7] && bits > 6'd8 && bits < 6'd{full}) sh <= {{sh[{k}:0], 1'b0}};
        end""".format(rest=rest, take="fall" if swap else "rise", give="rise" if swap else "fall", mode=self.p["mode"],
                      m=n - 1, k=n - 2, n=n, last=7 + n, full=8 + n)  # fmt: skip

    def formal_regs(self):
        n = self.p["data_bits"]
        return """    reg f_wrote;               // 这一帧写过了
    reg [{m}:0] f_word;       // 命令收完那一拍的 rdata
    reg [5:0] f_moved;         // 已经往外移了几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else if (!sel) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else begin
            if (we) f_wrote <= 1'b1;
            if (take && bits == 6'd7) f_word <= rdata;
            if (give && bits > 6'd8 && bits < 6'd{full}) f_moved <= f_moved + 6'd1;
        end
    // 到这时候该移了几位：收了一位、还没换下一位时少一
    wire [5:0] f_due = bits == 6'd8 ? 6'd0 : (bits == 6'd{full} || ssck[1] == 1'b{lvl}) ? bits - 6'd9 : bits - 6'd8;""".format(
            m=n - 1, full=8 + n, lvl=0 if self.p["mode"] in (1, 2) else 1)

    def guide(self):
        return """    reg [1:0] f_beat = 2'd0;
    always @(posedge clk) f_beat <= f_beat + 2'd1;
    (* anyconst *) reg f_write;
    always @* begin assume (rst_n == f_past); assume (!cs_n); assume (sclk == f_beat[1]); assume (mosi == f_write); end"""

    def formal(self):
        n = self.p["data_bits"]
        return """        if (f_ok) begin
            p_idle: assert ($past(sel) || (bits == 0 && cmd == 0));
            p_command: assert (!($past(sel) && $past(bits) >= 8) || cmd == $past(cmd));
            c_write: cover (we);
            c_read: cover (bits == 6'd{full} && !cmd[7]);
        end
        if (rst_n) begin
            p_quiet: assert (sel || (!we && !miso));
            p_bits: assert (bits <= 6'd{full});
            p_when: assert (!we || (cmd[7] && bits == 6'd{last}));
            p_once: assert (!f_wrote || (!we && bits == 6'd{full}));
            p_snapshot: assert (!(bits >= 8 && !cmd[7]) || miso == (sel && f_word[({n} - 1 - f_moved) & {m}]));
            p_shift: assert ((!(bits >= 8 && !cmd[7]) || (sh == (f_word << f_moved) && f_moved == f_due))
                && (bits >= 8 || f_moved == 0));
        end""".format(full=8 + n, last=7 + n, n=n, m=n - 1)

    PROPS["p_shift"] = ("移位寄存器里就是快照的剩余部分", "The shift register holds what is left of the snapshot")

    def reset(self):
        r = 3 if self.p["mode"] >= 2 else 0
        return {"ssck": r, "scs": 3, "smo": 0, "bits": 0, "cmd": 0, "sh": 0}

    def _edges(self, s):
        rise, fall = int(s["ssck"] == 1), int(s["ssck"] == 2)
        return (fall, rise) if self.p["mode"] in (1, 2) else (rise, fall)

    def out(self, s, i):
        n = self.p["data_bits"]
        sel, mo = 1 - (s["scs"] >> 1), s["smo"] >> 1
        take = self._edges(s)[0]
        wr = s["cmd"] >> 7
        return {
            "miso": int(sel and s["bits"] >= 8 and not wr and s["sh"] >> (n - 1)),
            "raddr": (s["cmd"] << 1 | mo) & 0x7F,
            "we": int(sel and take and s["bits"] == 7 + n and wr),
            "waddr": s["cmd"] & 0x7F,
            "wdata": (s["sh"] << 1 | mo) & ones(n),
        }

    def next(self, s, i):
        n = self.p["data_bits"]
        t = {
            "ssck": (s["ssck"] << 1 | i["sclk"]) & 3,
            "scs": (s["scs"] << 1 | i["cs_n"]) & 3,
            "smo": (s["smo"] << 1 | i["mosi"]) & 3,
            "bits": 0,
            "cmd": 0,
            "sh": 0,
        }
        if s["scs"] >> 1:
            return t
        take, give = self._edges(s)
        bits, cmd, sh, mo = s["bits"], s["cmd"], s["sh"], s["smo"] >> 1
        t.update(bits=bits, cmd=cmd, sh=sh)
        if take and bits < 8 + n:
            t["bits"] = bits + 1
            if bits < 8:
                t["cmd"] = (cmd << 1 | mo) & 0xFF
                if bits == 7:
                    t["sh"] = 0 if t["cmd"] >> 7 else i["rdata"]
            elif cmd >> 7:
                t["sh"] = (sh << 1 | mo) & ones(n)
        if give and not cmd >> 7 and 8 < bits < 8 + n:
            t["sh"] = (sh << 1) & ones(n)
        return t

    def stimulus(self, r, n):
        """一帧接一帧，读写都有，偶尔半路放开片选、多给几个时钟"""
        w, mode, top = self.p["data_bits"], self.p["mode"], ones(self.p["data_bits"])
        rest, late = mode >> 1, mode & 1
        left, rdata = n, r.randint(0, top)
        while left > 0:
            half, bits = r.randint(4, 6), 8 + w + r.choice([0, 0, 0, 0, 2, -3])
            word = [r.randint(0, 1) for _ in range(bits)]
            line = [(rest, 1, 0)] * r.randint(3, 9) + [(rest, 0, word[0])] * half
            for b in word:
                line += [(rest ^ 1 if late else rest, 0, b)] * half + [(rest if late else rest ^ 1, 0, b)] * half
            line += [(rest, 0, 0)] * half + [(rest, 1, 0)] * 4
            for ck, cs, mo in line:
                if r.random() < 0.02:
                    rdata = r.randint(0, top)
                left -= 1
                if left >= 0:
                    yield {"sclk": ck, "cs_n": cs, "mosi": mo, "rdata": rdata}
