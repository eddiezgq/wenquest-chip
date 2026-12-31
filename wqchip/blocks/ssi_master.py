# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class SsiMaster(Block):
    TYPE, GROUP = "ssi_master", "comm"
    TITLE = ("SSI 主机", "SSI master")
    ABOUT = (
        "读绝对值编码器。平时时钟是高；启动后出正好 bits 个低高脉冲，每个高电平结束时收一位，高位在前；收完保持高电平 gap 拍，再给结果。"
        "格雷码编码器的读数会换成二进制。高低各 half 拍，写 0 当 1；半周期至少 4 拍，留给同步。",
        "Reads an absolute encoder. The clock rests high; a start gives exactly the set number of low-high pulses and takes one bit at the end of each "
        "high, most significant bit first. The clock then rests for gap clocks before the result. Gray code is converted to binary. Low and high "
        "last half clocks each (0 counts as 1); use at least 4 to leave room for the synchroniser.",
    )
    PARAMS = {
        "bits": Param(16, 8, 32, zh="编码器位数", en="Encoder bits"),
        "code": Param("gray", choices=("gray", "binary"), zh="编码器输出：gray 格雷码，binary 二进制", en="Encoder code: gray or binary"),
        "time_bits": Param(12, 4, 16, zh="时间设定的位数", en="Bits of the time settings"),
    }
    SETS = (
        {"bits": 8, "code": "binary", "time_bits": 4},
        {"bits": 24, "code": "binary", "time_bits": 12},
        {"bits": 32, "code": "gray", "time_bits": 16},
    )
    PROPS = {
        "p_clocks": ("一次读数，时钟个数正好", "One reading gives exactly the set number of clocks"),
        "p_rest": ("不读的时候时钟保持高", "The clock rests high"),
        "p_low": ("时钟低电平正好是设定的长度", "Every low lasts exactly the set time"),
        "p_word": ("先收到的在高位，一位不错", "The first bit is the top bit, and no bit is wrong"),
        "p_code": ("换出来的二进制再变回格雷码，和收到的一样", "Turning the result back to Gray code gives what was received"),
        "p_keep": ("没读完之前，旧结果不变", "The old result stays until the reading ends"),
        "p_time": ("内部计数和从外面数的一样", "Internal counters agree with the outside count"),
        "c_done": ("能读完一次", "One reading can complete"),
    }
    DEPTH = 2
    RESETS = 6000
    EXCUSED = {"inv A[9] | case (st)": "读完回到空闲时，倒计时里剩什么数都没人用，下次启动会重新装"}

    @property
    def COVER(self):
        return 2 * self.p["bits"] + 10

    def ports(self):
        n, t = self.p["bits"], self.p["time_bits"]
        return [
            inp("start", 1, "启动", "Start"),
            inp("sdi", 1, "编码器来的数据", "Data from the encoder"),
            inp("half", t, "半周期几拍", "Half period"),
            inp("gap", t, "收完等几拍", "Rest after a reading"),
            out("sck", 1, "给编码器的时钟", "Clock to the encoder"),
            out("q", n, "读数", "Reading"),
            out("valid", 1, "有新读数，出一拍", "New reading, one clock"),
            out("busy", 1, "正在读", "Reading"),
        ]

    def body(self):
        n, t = self.p["bits"], self.p["time_bits"]
        if self.p["code"] == "gray":
            turn = "\n".join("    assign word[{}] = ^sh[{}:{}];".format(k, n - 1, k) for k in range(n))
        else:
            turn = "    assign word = sh;"
        return """
    localparam [1:0] IDLE = 2'd0, LOW = 2'd1, HIGH = 2'd2, REST = 2'd3;
    reg [1:0] st, sd;          // 状态；数据的两级同步
    reg [{tm}:0] t, half_r;
    reg [5:0] n;               // 已收几位
    reg [{m}:0] sh, q_r;
    reg valid_r;
    wire [{m}:0] word;         // 换成二进制
{turn}
    wire last = t == {t}'d1;
    wire [{tm}:0] half_1 = (half == {t}'d0) ? {t}'d1 : half;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= IDLE; sd <= 2'b00; t <= {t}'d1; half_r <= {t}'d1; n <= 6'd0; sh <= {b}'d0; q_r <= {b}'d0; valid_r <= 1'b0;
        end else begin
            sd <= {{sd[0], sdi}};
            valid_r <= 1'b0;
            if (st == IDLE) begin
                if (start) begin st <= LOW; half_r <= half_1; t <= half_1; n <= 6'd0; end
            end else if (!last) t <= t - {t}'d1;
            else case (st)
                LOW: begin st <= HIGH; t <= half_r; end
                HIGH: begin
                    sh <= {{sh[{k}:0], sd[1]}};
                    n <= n + 6'd1;
                    if (n == 6'd{e}) begin st <= REST; t <= (gap == {t}'d0) ? {t}'d1 : gap; end
                    else begin st <= LOW; t <= half_r; end
                end
                default: begin st <= IDLE; q_r <= word; valid_r <= 1'b1; end
            endcase
        end
    assign sck = st != LOW;
    assign q = q_r;
    assign valid = valid_r;
    assign busy = st != IDLE;""".format(tm=t - 1, t=t, m=n - 1, b=n, k=n - 2, e=n - 1, turn=turn)

    def formal_regs(self):
        n, t = self.p["bits"], self.p["time_bits"]
        at = "({} - f_falls)".format(n) + (" & {}".format(n - 1) if n & (n - 1) == 0 else "")  # 位数是 2 的幂时顺手截位
        return """    reg [5:0] f_falls;          // 从外面数：这一次读数时钟降了几下
    reg [{t}:0] f_low;          // 这一段低电平几拍了
    reg [{m}:0] f_word;         // 从外面收：第一位放最高
    reg f_was;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_falls <= 0; f_low <= 0; f_word <= 0; f_was <= 1'b1; end
        else begin
            f_was <= sck;
            f_low <= sck ? 0 : f_low + 1;
            if (!busy && start) begin f_falls <= 0; f_word <= 0; end
            else begin
                if (!sck && f_was) f_falls <= f_falls + 1;
                if (st == HIGH && last) f_word[{at}] <= sd[1];
            end
        end
    wire [5:0] f_now = f_falls + (!sck && f_was);
    wire [{m}:0] f_gray = q ^ (q >> 1);""".format(t=t, m=n - 1, at=at)

    def formal(self):
        n = self.p["bits"]
        back = "f_gray" if self.p["code"] == "gray" else "q"
        return """        if (f_ok) begin
            p_clocks: assert (!valid || f_now == {n});
            p_low: assert (!(sck && $past(!sck)) || $past(f_low) + 1 == half_r);
            p_code: assert (!valid || {back} == f_word);
            p_keep: assert (valid || q == $past(q));
            c_done: cover (valid && q != 0);
        end
        if (rst_n) begin
            p_rest: assert (busy || sck);
            p_word: assert (!busy || (n < {n} ? (st != REST && (f_word >> ({n} - n)) == (sh & ((33'd1 << n) - 1))) : (st == REST && sh == f_word)));
            p_time: assert (t != 0 && half_r != 0 && (st != LOW || (f_low + t == half_r && f_low < half_r && f_was == (f_low == 0)))
                && (st != HIGH || f_now == n + 1) && (st != LOW || f_now == n + 1)
                && (st != REST || f_now == {n}) && (!valid || (st == IDLE && f_now == {n} && sh == f_word))
                && (n == {n} || (f_word & (({one} << ({n} - n)) - 1)) == 0 || !busy));
        end""".format(n=n, back=back, one="33'd1")

    def guide(self):
        return "    always @* begin assume (rst_n == f_past); assume (start); assume (half == 1); assume (gap == 1); assume (sdi); end"

    def reset(self):
        return {"st": 0, "sd": 0, "t": 1, "half": 1, "n": 0, "sh": 0, "q": 0, "valid": 0}

    def out(self, s, i):
        return {"sck": int(s["st"] != 1), "q": s["q"], "valid": s["valid"], "busy": int(s["st"] != 0)}

    def next(self, s, i):
        n = self.p["bits"]
        t = dict(s, sd=(s["sd"] << 1 | i["sdi"]) & 3, valid=0)
        if s["st"] == 0:
            if i["start"]:
                t.update(st=1, half=i["half"] or 1, t=i["half"] or 1, n=0)
        elif s["t"] != 1:
            t["t"] = s["t"] - 1
        elif s["st"] == 1:
            t.update(st=2, t=s["half"])
        elif s["st"] == 2:
            t.update(sh=(s["sh"] << 1 | s["sd"] >> 1) & ones(n), n=s["n"] + 1)
            t.update(dict(st=3, t=i["gap"] or 1) if s["n"] == n - 1 else dict(st=1, t=s["half"]))
        else:
            q = s["sh"]
            if self.p["code"] == "gray":
                for k in (16, 8, 4, 2, 1):
                    q ^= q >> k
            t.update(st=0, q=q, valid=1)
        return t

    def stimulus(self, r, n):
        top, now = ones(self.p["time_bits"]), {"half": 4, "gap": 9}
        for _ in range(n):
            if r.random() < 0.004:
                now["half"], now["gap"] = min(top, r.choice([0, 1, 2, 4, 7, 11, 1, 2, 4, r.randint(0, 1500)])), min(top, r.choice([0, 1, 5, 30, 1 << r.randrange(self.p["time_bits"]), r.randint(0, 4095)]))
            yield dict(now, start=int(r.random() < 0.1), sdi=int(r.random() < 0.5))
