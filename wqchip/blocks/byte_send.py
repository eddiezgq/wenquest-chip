# -*- coding: utf-8 -*-
from .base import Block, Param, inp, ones, out


class ByteSend(Block):
    TYPE, GROUP = "byte_send", "comm"
    TITLE = ("拆字节发送", "Byte sender")
    ABOUT = (
        "把一个宽数据拆成一帧字节，一个个交给串口：帧头、数据（高字节在前）、校验和（数据各字节相加，取低 8 位）。"
        "串口缓冲满了就等；一帧没交完又来新数据，新的不要，报 missed。",
        "Splits a wide value into a frame of bytes for the UART: header, data (high byte first), checksum (low 8 bits of the sum of the data bytes). "
        "It waits while the UART buffer is full. New data that arrives before a frame is handed over is dropped and reported as missed.",
    )
    PARAMS = {
        "bytes": Param(2, 1, 8, zh="数据几个字节", en="Data bytes"),
        "head": Param(0xA5, 0, 255, zh="帧头", en="Header byte"),
    }
    SETS = ({"bytes": 1, "head": 0}, {"bytes": 3, "head": 0xA5}, {"bytes": 8, "head": 0xFF})
    PROPS = {
        "p_byte": ("交出去的字节，次序和内容都对", "Every byte handed over is the right one in the right order"),
        "p_sum": ("校验和对", "The checksum is right"),
        "p_wait": ("串口满了就原地等，不丢字节", "It waits while the UART is full and loses nothing"),
        "p_total": ("一帧的字节数正好", "A frame has exactly the right number of bytes"),
        "p_missed": ("没交完又来的，不要并报告", "New data during a frame is dropped and reported"),
        "p_quiet": ("没事不出字节", "No bytes without data"),
        "c_done": ("能交完一帧", "A frame can be handed over"),
    }
    DEPTH = 2

    def ports(self):
        return [
            inp("load", 1, "有新数据", "New data"),
            inp("word", 8 * self.p["bytes"], "数据", "Data"),
            inp("full", 1, "串口缓冲满", "UART buffer full"),
            out("data", 8, "这个字节", "Byte"),
            out("we", 1, "交给串口", "Hand over to the UART", ["full"]),
            out("busy", 1, "这一帧还没交完", "Frame not finished"),
            out("missed", 1, "丢了一个新数据，出一拍", "New data dropped, one clock"),
        ]

    def body(self):
        b = self.p["bytes"]
        n = 8 * b
        move = "{{sh[{}:0], 8'd0}}".format(n - 9) if b > 1 else "8'd0"
        return """
    reg [3:0] left;            // 还要交几个字节；头一个是帧头，最后一个是校验和
    reg [{m}:0] sh;
    reg [7:0] sum;
    reg missed_r;
    wire head = left == 4'd{t}, tail = left == 4'd1;
    assign busy = left != 4'd0;
    assign we = busy & ~full;
    assign data = head ? 8'h{h:02X} : tail ? sum : sh[{m}:{k}];
    assign missed = missed_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin left <= 4'd0; sh <= {n}'d0; sum <= 8'd0; missed_r <= 1'b0; end
        else begin
            missed_r <= load & busy;
            if (!busy) begin
                if (load) begin left <= 4'd{t}; sh <= word; sum <= 8'd0; end
            end else if (we) begin
                left <= left - 4'd1;
                if (!head && !tail) begin sum <= sum + sh[{m}:{k}]; sh <= {move}; end
            end
        end""".format(m=n - 1, n=n, k=n - 8, t=b + 2, h=self.p["head"], move=move)

    def formal_regs(self):
        return """    reg [{m}:0] f_word;        // 收下的数据
    reg [3:0] f_sent;          // 从外面数：这一帧交了几个
    reg [7:0] f_sum;           // 从外面加：交出去的数据字节之和
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_word <= 0; f_sent <= 0; f_sum <= 0; end
        else if (load && !busy) begin f_word <= word; f_sent <= 0; f_sum <= 0; end
        else if (we) begin
            f_sent <= f_sent + 1;
            if (f_sent != 0 && f_sent != {t}) f_sum <= f_sum + data;
        end""".format(m=8 * self.p["bytes"] - 1, t=self.p["bytes"] + 1)

    def formal(self):
        b = self.p["bytes"]

        def byte(k):  # 第 k 个数据字节，0 是最高的
            return "f_word[{}:{}]".format(8 * (b - k) - 1, 8 * (b - k - 1))

        order = " && ".join("(f_sent != {} || data == {})".format(k + 1, byte(k)) for k in range(b))
        rest = " && ".join("(f_sent != {} || sh == ((f_word << {}) & {}'h{:X}))".format(k + (1 if k else 0), 8 * k, 8 * b, ones(8 * b)) for k in range(b + 1))
        return """        if (f_ok) begin
            p_wait: assert (!($past(busy) && $past(full)) || (busy && data == $past(data)));
            p_missed: assert (missed == ($past(load) && $past(busy)));
            p_total: assert (!($past(busy) && !busy) || f_sent == {t});
            c_done: cover ($past(busy) && !busy && f_word != 0);
        end
        if (rst_n) begin
            p_quiet: assert (busy || !we);
            p_byte: assert (!busy || ((f_sent != 0 || data == 8'h{h:02X}) && {order} && (f_sent != {b1} || data == sum)));
            p_sum: assert (!busy || sum == f_sum);
            p_keep: assert (!busy || (left + f_sent == {t} && left <= {t} && {rest}
                && (f_sent != 1 || sh == f_word) && (f_sent != 0 || (sh == f_word && sum == 0))));
        end""".format(t=b + 2, h=self.p["head"], order=order, b1=b + 1, rest=rest)

    PROPS["p_keep"] = ("剩下没交的就是数据的后半截", "What is left is the rest of the data")

    def reset(self):
        return {"left": 0, "sh": 0, "sum": 0, "missed": 0}

    def out(self, s, i):
        b = self.p["bytes"]
        top = s["sh"] >> 8 * (b - 1)
        return {
            "data": self.p["head"] if s["left"] == b + 2 else s["sum"] if s["left"] == 1 else top,
            "we": int(s["left"] != 0 and not i["full"]),
            "busy": int(s["left"] != 0),
            "missed": s["missed"],
        }

    def next(self, s, i):
        b = self.p["bytes"]
        t = dict(s, missed=int(i["load"] and s["left"] != 0))
        if s["left"] == 0:
            if i["load"]:
                t.update(left=b + 2, sh=i["word"], sum=0)
        elif not i["full"]:
            t["left"] = s["left"] - 1
            if 1 < s["left"] < b + 2:
                t.update(sum=(s["sum"] + (s["sh"] >> 8 * (b - 1))) & 0xFF, sh=(s["sh"] << 8) & ones(8 * b))
        return t

    def stimulus(self, r, n):
        full = 0
        for _ in range(n):
            if r.random() < 0.3:
                full ^= 1
            yield {"load": int(r.random() < 0.1), "word": r.randint(0, ones(8 * self.p["bytes"])), "full": full}
