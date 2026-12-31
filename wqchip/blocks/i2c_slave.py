# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out

IDLE, ADDR, REG, WR, RD, ACK, MACK = range(7)


class I2cSlave(Block):
    TYPE, GROUP = "i2c_slave", "comm"
    TITLE = ("I²C 从机", "I2C slave")
    ABOUT = (
        "写：地址、寄存器号、数据；读：先写寄存器号，再重新起始去读。数据高位在前，多字节的高字节在前；接着读写就自动到下一个寄存器。不拖时钟。"
        "sda_low 为 1 时把数据线拉低：V1 没有双向引脚，芯片外要接一个开漏管，把 sda_low 变成拉低，再把数据线接回 sda。",
        "Write: address, register number, data. Read: write the register number, then a repeated start. Most significant bit and byte first; going on "
        "moves to the next register. The clock is never stretched. sda_low = 1 means pull the data line low: V1 has no two-way pins, so an open-drain "
        "transistor outside the chip pulls the line and the line itself is wired back to sda.",
    )
    PARAMS = {
        "address": Param(0x36, 0x08, 0x77, zh="7 位从机地址", en="7-bit slave address"),
        "data_bits": Param(16, choices=(8, 16, 32), zh="数据位数", en="Data width"),
    }
    SETS = ({"address": 0x08, "data_bits": 8}, {"address": 0x36, "data_bits": 16}, {"address": 0x77, "data_bits": 32})
    PROPS = {
        "p_polite": ("地址不对，绝不拉低数据线、不写寄存器", "With another address it never pulls the line and never writes"),
        "p_free": ("起始、停止以后马上放开数据线", "The line is released right after a start or stop"),
        "p_calm": ("只在时钟刚变低时动数据线，不会弄出假的起始、停止", "The line changes only just after the clock falls, so no false start or stop"),
        "p_idle": ("停止以后回到空闲", "A stop always returns to idle"),
        "p_write": ("写进去的就是线上最近收到的那几个字节，收齐才写", "A write holds exactly the last bytes from the line, and only when complete"),
        "p_read": ("往外送的是装入那一拍的快照，一位不错", "What is sent is the snapshot taken at loading, every bit right"),
        "p_address": ("从起始数起，收到的头八位就是地址字节", "The first eight bits after a start are the address byte"),
        "p_state": ("内部计数不出界", "Internal counters stay in range"),
        "c_write": ("能写完一个寄存器", "A register can be written"),
        "c_read": ("能读完一个字节", "A byte can be read"),
    }
    DEPTH = 2
    RESETS = 3000
    EXCUSED = {
        "const1 B[57] | case (st)": "收数据时，暂存器的高 8 位只是上一个字节推上去的旧数，没人再用；要写的数取的是低 8 位和刚收到的字节",
    }

    @property
    def COVER(self):
        return 4 * (18 + self.p["data_bits"] // 8 * 9) + 16

    def ports(self):
        n = self.p["data_bits"]
        return [
            inp("scl", 1, "I²C 时钟线", "I2C clock line"),
            inp("sda", 1, "I²C 数据线", "I2C data line"),
            out("sda_low", 1, "1：把数据线拉低", "1 = pull the data line low"),
            out("raddr", 7, "要读的寄存器", "Register to read"),
            inp("rdata", n, "那个寄存器的值", "Its value"),
            out("we", 1, "写寄存器", "Write a register"),
            out("waddr", 7, "写哪个", "Which one"),
            out("wdata", n, "写什么", "What to write"),
        ]

    def body(self):
        n = self.p["data_bits"]
        b = n // 8
        return """
    localparam [2:0] IDLE = 3'd0, ADDR = 3'd1, REG = 3'd2, WR = 3'd3, RD = 3'd4, ACK = 3'd5, MACK = 3'd6;
    reg [2:0] c, d;            // 时钟线、数据线：两级同步，再留上一拍
    wire up = c[1] & ~c[2], dn = ~c[1] & c[2];
    wire begins = c[1] & c[2] & ~d[1] & d[2], ends = c[1] & c[2] & d[1] & ~d[2];
    reg [2:0] st, then_;       // 状态；应答完去哪
    reg [3:0] n;               // 这个字节走了几位
    reg [1:0] k;               // 这个数据走了几个字节
    reg [7:0] sh;
    reg [{m}:0] word;
    reg [6:0] ptr;             // 寄存器号
    reg low, more;             // 拉低数据线；主机还要
    wire full = dn && n == 4'd8;
    wire last = k == 2'd{lb};
    wire stay = !begins && !ends;
    wire [{m}:0] word_in = {join};
    assign sda_low = low;
    assign raddr = (st == MACK) ? ptr + 7'd1 : ptr;
    assign we = stay && st == WR && full && last;
    assign waddr = ptr;
    assign wdata = word_in;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            c <= 3'b111; d <= 3'b111; st <= IDLE; then_ <= IDLE; n <= 4'd0; k <= 2'd0; sh <= 8'd0; word <= {n}'d0;
            ptr <= 7'd0; low <= 1'b0; more <= 1'b0;
        end else begin
            c <= {{c[1:0], scl}}; d <= {{d[1:0], sda}};
            if (begins) begin st <= ADDR; n <= 4'd0; low <= 1'b0; sh <= 8'd0; end
            else if (ends) begin st <= IDLE; low <= 1'b0; end
            else case (st)
                ADDR, REG, WR: begin
                    if (up && n != 4'd8) begin sh <= {{sh[6:0], d[1]}}; n <= n + 4'd1; end
                    if (full) begin
                        n <= 4'd0; st <= ACK; low <= 1'b1;
                        case (st)
                            ADDR: if (sh[7:1] == 7'h{addr:02X}) then_ <= sh[0] ? RD : REG;
                                  else begin st <= IDLE; low <= 1'b0; end
                            REG: begin ptr <= sh[6:0]; k <= 2'd0; then_ <= WR; end
                            default: begin
                                word <= word_in; k <= last ? 2'd0 : k + 2'd1;
                                if (last) ptr <= ptr + 7'd1;
                            end
                        endcase
                    end
                end
                ACK: if (dn) begin
                    st <= then_; low <= 1'b0; n <= 4'd0;
                    if (then_ == RD) begin word <= rdata; low <= ~rdata[{m}]; k <= 2'd0; end
                end
                RD: begin
                    if (up && n != 4'd8) n <= n + 4'd1;
                    if (full) begin low <= 1'b0; st <= MACK; more <= 1'b0; end
                    else if (dn && n != 4'd0) begin word <= {{word[{m1}:0], 1'b0}}; low <= ~word[{m1}]; end
                end
                MACK: begin
                    if (up) more <= ~d[1];
                    if (dn) begin
                        n <= 4'd0;
                        if (!more) st <= IDLE;
                        else begin
                            st <= RD;
                            if (last) begin k <= 2'd0; ptr <= ptr + 7'd1; word <= rdata; low <= ~rdata[{m}]; end
                            else begin k <= k + 2'd1; word <= {{word[{m1}:0], 1'b0}}; low <= ~word[{m1}]; end
                        end
                    end
                end
                default: ;
            endcase
        end""".format(n=n, m=n - 1, m1=n - 2, lb=b - 1, join="{{word[{}:0], sh}}".format(n - 9) if b > 1 else "sh", addr=self.p["address"])

    def formal_regs(self):
        n = self.p["data_bits"]
        return """    reg [3:0] f_cnt;           // 从外面数：起始以后头八位
    reg [7:0] f_byte;
    reg f_live;                // 起始以后，还没停止
    reg [{m}:0] f_line;        // 收数据时线上来的位（不含应答）
    reg [5:0] f_got;           // 其中属于这个数据的有几位
    reg [{m}:0] f_snap;        // 装入那一拍的 rdata
    reg [5:0] f_moved;         // 已经往外移了几位
    wire f_me = f_live && f_cnt == 4'd8 && f_byte[7:1] == 7'h{addr:02X};
    wire f_load = stay && dn && ((st == ACK && then_ == RD) || (st == MACK && more && last));
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_cnt <= 0; f_byte <= 0; f_live <= 1'b0; f_line <= 0; f_got <= 0; f_snap <= 0; f_moved <= 0; end
        else begin
            if (begins) begin f_cnt <= 0; f_byte <= 0; f_live <= 1'b1; end
            else if (ends) f_live <= 1'b0;
            else if (f_live && up && f_cnt != 8) begin f_byte <= {{f_byte[6:0], d[1]}}; f_cnt <= f_cnt + 1; end
            if (stay && st == WR && up && n != 8) begin f_line <= {{f_line[{m1}:0], d[1]}}; f_got <= f_got + 1; end
            if (we || (stay && st == REG)) f_got <= 0;
            if (f_load) begin f_snap <= rdata; f_moved <= 0; end
            else if (stay && dn && ((st == RD && n != 0 && n != 8) || (st == MACK && more))) f_moved <= f_moved + 1;
        end
    wire f_hear = st == WR || (st == ACK && then_ == WR);   // 正在收数据
    wire f_talk = st == RD || st == MACK;                    // 正在送数据
    wire [{m}:0] f_whole = {whole};""".format(
            m=n - 1, m1=n - 2, addr=self.p["address"], whole="{{word[{}:0], sh}}".format(n - 9) if n > 8 else "sh")

    def formal(self):
        n = self.p["data_bits"]
        return """        if (f_ok) begin
            p_free: assert (!$past(begins || ends) || !sda_low);
            p_calm: assert (sda_low == $past(sda_low) || $past(dn || begins || ends));
            p_idle: assert (!$past(ends) || $past(begins) || st == IDLE);
            c_write: cover (we);
            c_read: cover (st == MACK && $past(st) == RD);
        end
        if (rst_n) begin
            p_polite: assert ((!sda_low && !we && st != ACK && st != REG && !f_hear && !f_talk) || f_me);
            p_write: assert (!we || (wdata == f_line && f_got == {n}));
            p_read: assert (!f_talk || (word == (f_snap << f_moved) && (st == MACK ? !sda_low : sda_low == !(f_snap[({n} - 1 - f_moved) & {m}]))));
            p_address: assert (st != ADDR || (f_live && f_cnt == n && f_byte == sh));
            p_state: assert (n <= 8 && k <= {lb} && st != 3'd7 && (then_ == IDLE || then_ == REG || then_ == WR || then_ == RD)
                && (st != ACK || (then_ != IDLE && n == 0 && low)) && (st == ACK || st == RD || !low)
                && (st != WR || (f_got == 8 * k + n && (n == 0 || (sh & ((9'd1 << n) - 1)) == (f_line & ((33'd1 << n) - 1)))))
                && (!f_hear || st == WR || f_got == 8 * k) && (st != REG || f_got == 0 || n == 0)
                && (st != WR || ((f_line >> n) & {keep}) == (word & {keep}))
                && (!(st == ACK && then_ == WR) || (f_line & {keep}) == (word & {keep}))
                && (!f_talk || f_moved == 8 * k + (st == MACK ? 7 : n == 0 ? 0 : c[2] ? n - 1 : n))
                // 时钟线的高低和走到第几位对得上：刚进来是低，收满八位是高
                && (!(st == REG || st == WR || st == RD) || ((n != 0 || !c[2]) && (n != 8 || c[2]))) && (st != ADDR || n != 8 || c[2])
                && (st != MACK || n == 8) && (st != WR || then_ == WR));
        end""".format(n=n, m=n - 1, lb=n // 8 - 1, keep="((33'd1 << (8 * k)) - 1)")

    def guide(self):
        n = self.p["data_bits"]
        # 主机发：起始，地址加读写位，应答位放开，再是全 0 的寄存器号和数据
        head = "".join(str(self.p["address"] >> i & 1) for i in range(6, -1, -1))
        total = 18 + n // 8 * 9
        bits = head + "R1" + ("000000001" * (total // 9 - 1))
        value = "{" + ", ".join("f_rw" if b == "R" else "1'b" + b for b in bits) + "}"
        return """    reg [9:0] f_t = 0;
    (* anyconst *) reg f_rw;
    wire [0:{e}] f_say = {v};
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin
        assume (rst_n == f_past);
        assume (scl == (f_t[1] || f_t < 8));
        assume (sda == (f_t < 6 ? 1'b1 : f_t < 8 ? 1'b0 : f_t < {t} ? f_say[(f_t - 8) >> 2] : 1'b1));
    end""".format(e=total - 1, v=value, t=8 + 4 * total)

    # ---------------------------------------------------------------- 参考模型
    def reset(self):
        return {"c": 7, "d": 7, "st": IDLE, "then": IDLE, "n": 0, "k": 0, "sh": 0, "word": 0, "ptr": 0, "low": 0, "more": 0}

    def _see(self, s):
        c, d = (s["c"] >> 1 & 1, s["c"] >> 2 & 1), (s["d"] >> 1 & 1, s["d"] >> 2 & 1)
        return {"up": c == (1, 0), "dn": c == (0, 1), "begins": c == (1, 1) and d == (0, 1), "ends": c == (1, 1) and d == (1, 0), "bit": d[0]}

    def out(self, s, i):
        e, n = self._see(s), self.p["data_bits"]
        last = s["k"] == n // 8 - 1
        return {
            "sda_low": s["low"],
            "raddr": (s["ptr"] + (s["st"] == MACK)) & 0x7F,
            "we": int(not e["begins"] and not e["ends"] and s["st"] == WR and e["dn"] and s["n"] == 8 and last),
            "waddr": s["ptr"],
            "wdata": (s["word"] << 8 | s["sh"]) & ones(n),
        }

    def next(self, s, i):
        w = self.p["data_bits"]
        e, last = self._see(s), s["k"] == w // 8 - 1
        t = dict(s, c=(s["c"] << 1 | i["scl"]) & 7, d=(s["d"] << 1 | i["sda"]) & 7)
        full = e["dn"] and s["n"] == 8

        def load():
            t.update(word=i["rdata"], low=1 - (i["rdata"] >> (w - 1)), k=0)

        def shift():
            t.update(word=(s["word"] << 1) & ones(w), low=1 - (s["word"] >> (w - 2) & 1))

        if e["begins"]:
            t.update(st=ADDR, n=0, low=0, sh=0)
        elif e["ends"]:
            t.update(st=IDLE, low=0)
        elif s["st"] in (ADDR, REG, WR):
            if e["up"] and s["n"] != 8:
                t.update(sh=(s["sh"] << 1 | e["bit"]) & 0xFF, n=s["n"] + 1)
            if full:
                t.update(n=0, st=ACK, low=1)
                if s["st"] == ADDR:
                    if s["sh"] >> 1 == self.p["address"]:
                        t["then"] = RD if s["sh"] & 1 else REG
                    else:
                        t.update(st=IDLE, low=0)
                elif s["st"] == REG:
                    t.update(ptr=s["sh"] & 0x7F, k=0, then=WR)
                else:
                    t.update(word=(s["word"] << 8 | s["sh"]) & ones(w), k=0 if last else s["k"] + 1)
                    if last:
                        t["ptr"] = (s["ptr"] + 1) & 0x7F
        elif s["st"] == ACK and e["dn"]:
            t.update(st=s["then"], low=0, n=0)
            if s["then"] == RD:
                load()
        elif s["st"] == RD:
            if e["up"] and s["n"] != 8:
                t["n"] = s["n"] + 1
            if full:
                t.update(low=0, st=MACK, more=0)
            elif e["dn"] and s["n"]:
                shift()
        elif s["st"] == MACK:
            if e["up"]:
                t["more"] = 1 - e["bit"]
            if e["dn"]:
                t["n"] = 0
                if not s["more"]:
                    t["st"] = IDLE
                else:
                    t["st"] = RD
                    if last:
                        load()
                        t["ptr"] = (s["ptr"] + 1) & 0x7F
                    else:
                        shift()
                        t["k"] = s["k"] + 1
        return t

    def stimulus(self, r, n):
        """当一回主机：读、写、叫别人、写一半停、重新起始都有；数据线按“线与”算上从机自己拉低的"""
        w, s = self.p["data_bits"], self.reset()
        rdata, todo = 0, []

        def bit(v, q):
            return [(0, v)] * q + [(1, v)] * q

        def byte(v, q):
            return [x for k in range(7, -1, -1) for x in bit(v >> k & 1, q)]

        for _ in range(n):
            if not todo:
                q = r.randint(4, 7)
                who = self.p["address"] if r.random() < 0.85 else r.randint(0, 127)
                todo = [(1, 1)] * r.randint(q, 30) + [(1, 0)] * q
                todo += byte(who << 1, q) + bit(1, q) + byte(r.choice([0, 1, 5, 0x7F, r.randint(0, 255)]), q) + bit(1, q)
                x = r.random()
                if x < 0.45:
                    for _b in range(r.choice([1, 2, 3, 4]) * w // 8):
                        todo += byte(r.randint(0, 255), q) + bit(1, q)
                    if r.random() < 0.15:
                        todo += byte(r.randint(0, 255), q)[: r.randint(1, 15) * q]
                elif x < 0.9:
                    todo += [(0, 1)] * q + [(1, 1)] * q + [(1, 0)] * q + byte(who << 1 | 1, q) + bit(1, q)
                    count = r.choice([1, 2, 3]) * w // 8
                    for k in range(count):
                        todo += byte(0xFF, q) + bit(int(k == count - 1), q)
                todo += [(0, 0)] * q + [(1, 0)] * q + [(1, 1)] * q
            c, d = todo.pop(0)
            if r.random() < 0.01:
                rdata = r.randint(0, ones(w))
            i = {"scl": c, "sda": d & (1 - s["low"]), "rdata": rdata}
            s = self.next(s, i)
            yield i
