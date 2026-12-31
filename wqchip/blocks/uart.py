# -*- coding: utf-8 -*-
from .base import Block, Param, inp, out


class Uart(Block):
    TYPE, GROUP = "uart", "comm"
    TITLE = ("串口", "UART")
    ABOUT = (
        "收发 8 位数据，低位在前。div 是一位占几拍，不到 4 当 4。收发各有一个小缓冲；发送缓冲满了再写不起作用，接收缓冲满了丢掉新来的并报 over，"
        "已收到的一个不丢。停止位不对或校验不对的字节不要，报 bad。",
        "Sends and receives 8-bit data, least significant bit first. div is the number of clocks per bit; below 4 counts as 4. Each side has a small "
        "buffer: writes to a full transmit buffer are ignored, a byte arriving at a full receive buffer is dropped and reported as over, and nothing "
        "already received is lost. A byte with a wrong stop or parity bit is dropped and reported as bad.",
    )
    PARAMS = {
        "parity": Param("none", choices=("none", "even", "odd"), zh="校验：none 无，even 偶，odd 奇", en="Parity"),
        "stops": Param(1, 1, 2, zh="停止位几个", en="Stop bits"),
        "depth": Param(4, choices=(1, 2, 4, 8), zh="收、发缓冲各几个字节", en="Bytes in each buffer"),
        "div_bits": Param(16, 4, 16, zh="div 的位数", en="Bits of div"),
    }
    SETS = (
        {"parity": "none", "stops": 1, "depth": 1, "div_bits": 4},
        {"parity": "even", "stops": 1, "depth": 4, "div_bits": 12},
        {"parity": "odd", "stops": 2, "depth": 8, "div_bits": 16},
    )
    PROPS = {
        "p_line": ("线上发出的就是起始位、数据、校验、停止位，次序不错", "The line carries start, data, parity and stop bits in order"),
        "p_bit": ("每一位正好占 div 拍", "Each bit lasts exactly div clocks"),
        "p_rest": ("不发的时候线上是高", "The line rests high"),
        "p_tx_fifo": ("发送缓冲先进先出，满了再写不影响已有的", "Transmit buffer is first-in first-out; writing when full harms nothing"),
        "p_rx_fifo": ("接收缓冲先进先出，满了不丢已收的", "Receive buffer is first-in first-out; nothing received is lost when full"),
        "p_over": ("满了又来新字节必报 over", "A byte arriving at a full buffer is always reported"),
        "p_sample": ("每一位都在正中间采", "Every bit is sampled in its middle"),
        "p_byte": ("收下的字节就是采到的八位，而且停止位、校验都对", "A byte that is kept is exactly the eight samples, with correct stop and parity"),
        "p_state": ("内部计数和从外面数的一样", "Internal counters agree with the outside count"),
        "c_sent": ("能发完一个字节", "A byte can be sent"),
        "c_got": ("能收下一个字节", "A byte can be received"),
    }
    DEPTH = 2
    RESETS = 2500

    @property
    def COVER(self):
        return 4 * self._n() + 16

    def _par(self):
        return self.p["parity"] != "none"

    def _n(self):
        """一帧几位：起始、8 位数据、校验、停止"""
        return 9 + self._par() + self.p["stops"]

    def ports(self):
        return [
            inp("div", self.p["div_bits"], "一位占几拍", "Clocks per bit"),
            inp("rx", 1, "接收线", "Receive line"),
            out("tx", 1, "发送线", "Transmit line"),
            inp("tx_data", 8, "要发的字节", "Byte to send"),
            inp("tx_we", 1, "写入发送缓冲", "Write to the transmit buffer"),
            out("tx_full", 1, "发送缓冲满", "Transmit buffer full"),
            out("tx_busy", 1, "还没发完", "Still sending"),
            out("rx_data", 8, "最早收到的字节", "Oldest received byte"),
            out("rx_valid", 1, "有收到的字节", "A received byte is waiting"),
            inp("rx_re", 1, "取走一个字节", "Take one byte"),
            out("rx_over", 1, "接收缓冲满，丢了新来的，出一拍", "Receive buffer full, new byte dropped, one clock"),
            out("rx_bad", 1, "停止位或校验不对，出一拍", "Wrong stop or parity bit, one clock"),
        ]

    @staticmethod
    def _fifo(name, d):
        """移位式的先进先出：第 0 个永远是最早的"""
        cw = d.bit_length()
        t = ["    reg [7:0] {};".format(", ".join("{}{}".format(name, k) for k in range(d))), "    reg [{}:0] {}_n;  // 存了几个".format(cw - 1, name)]
        wide = "{{" + "{}'d0, ".format(cw - 1) + "{}}}" if cw > 1 else "{}"  # 一位的信号补零到计数的位宽
        t.append("    wire [{}:0] {n}_after = {n}_n - {};  // 取走以后剩几个".format(cw - 1, wide.format(name + "_pop"), n=name))
        t.append("    always @(posedge clk or negedge rst_n)\n        if (!rst_n) begin {n}_n <= {c}'d0; {z} end".format(
            n=name, c=cw, z=" ".join("{}{} <= 8'd0;".format(name, k) for k in range(d))))
        t.append("        else begin\n            {n}_n <= {n}_after + {w};".format(n=name, w=wide.format(name + "_push")))
        for k in range(d):
            nxt = "{}{}".format(name, k + 1) if k + 1 < d else "8'd0"
            t.append("            {n}{k} <= ({n}_push && {n}_after == {c}'d{k}) ? {n}_in : {n}_pop ? {nxt} : {n}{k};".format(n=name, k=k, c=cw, nxt=nxt))
        t.append("        end")
        return "\n".join(t)

    def body(self):
        d, w, n, s = self.p["depth"], self.p["div_bits"], self._n(), self.p["stops"]
        cw = d.bit_length()
        par = {"none": "", "even": "^tf0, ", "odd": "~^tf0, "}[self.p["parity"]]
        bits = 9 + self._par()  # 接收要采几位（停止位只看第一个）
        good = {"none": "1'b1", "even": "^rs == 1'b0", "odd": "^rs == 1'b1"}[self.p["parity"]]
        return """
    wire [{wm}:0] div_1 = (div < {w}'d4) ? {w}'d4 : div;

    // ---- 发送缓冲
    wire tf_pop;
    wire tf_push = tx_we & ~tx_full;
    wire [7:0] tf_in = tx_data;
{tf}
    assign tx_full = tf_n == {cw}'d{d};

    // ---- 发送
    reg [{nm}:0] ts;            // 整帧，从低位往外送
    reg [3:0] tn;              // 还剩几位
    reg [{wm}:0] tt, tdiv;
    assign tf_pop = tn == 4'd0 && tf_n != {cw}'d0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ts <= {{{n}{{1'b1}}}}; tn <= 4'd0; tt <= {w}'d1; tdiv <= {w}'d4; end
        else if (tf_pop) begin ts <= {{{s}'d{sones}, {par}tf0, 1'b0}}; tn <= 4'd{n}; tt <= div_1; tdiv <= div_1; end
        else if (tn != 4'd0) begin
            if (tt != {w}'d1) tt <= tt - {w}'d1;
            else begin tt <= tdiv; ts <= {{1'b1, ts[{nm}:1]}}; tn <= tn - 4'd1; end
        end
    assign tx = ts[0];
    assign tx_busy = tn != 4'd0 || tf_n != {cw}'d0;

    // ---- 接收
    reg [1:0] sr;              // 两级同步
    reg [{bm}:0] rs;            // 收到的位，先到的在低位
    reg [3:0] rn;              // 还要采几位；0 是在等起始位
    reg [{wm}:0] rt, rdiv;
    reg waiting;               // 起始位还没确认
    reg over_r, bad_r;
    wire take = rn != 4'd0 && rt == {w}'d1;
    wire ends = take && !waiting && rn == 4'd1;  // 正在采停止位
    wire fine = sr[1] && {good};
    wire rf_push;
    wire rf_pop = rx_re & rx_valid;
    wire [7:0] rf_in = rs[7:0];
{rf}
    assign rx_valid = rf_n != {cw}'d0;
    assign rx_data = rf0;
    wire room = rf_after != {cw}'d{d};
    assign rf_push = ends && fine && room;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            sr <= 2'b11; rs <= {k}'d0; rn <= 4'd0; rt <= {w}'d1; rdiv <= {w}'d4; waiting <= 1'b0; over_r <= 1'b0; bad_r <= 1'b0;
        end else begin
            sr <= {{sr[0], rx}};
            over_r <= ends && fine && !room;
            bad_r <= ends && !fine;
            if (rn == 4'd0) begin
                if (!sr[1]) begin rn <= 4'd{b}; waiting <= 1'b1; rdiv <= div_1; rt <= div_1 >> 1; end
            end else if (!take) rt <= rt - {w}'d1;
            else begin
                rt <= rdiv;
                if (waiting) begin waiting <= 1'b0; if (sr[1]) rn <= 4'd0; end  // 半位以后又高了：是干扰，不算
                else begin rn <= rn - 4'd1; if (rn != 4'd1) rs <= {{sr[1], rs[{bm}:1]}}; end
            end
        end
    assign rx_over = over_r;
    assign rx_bad = bad_r;""".format(w=w, wm=w - 1, n=n, nm=n - 1, d=d, cw=cw, s=s, sones=(1 << s) - 1, par=par, b=bits, bm=bits - 2,
                                     tf=self._fifo("tf", d), rf=self._fifo("rf", d), good=good, k=bits - 1)

    def formal_regs(self):
        n, w = self._n(), self.p["div_bits"]
        bits = 9 + self._par()
        par = {"none": "", "even": "^tf0, ", "odd": "~^tf0, "}[self.p["parity"]]
        return """    reg [{nm}:0] f_frame;       // 这一帧该发的位
    reg [{w}:0] f_age, f_rage;  // 这一位发了几拍；离上次采样（或刚开始）几拍
    reg [{bm}:0] f_seen;        // 从外面收：第几次采到的放第几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_frame <= 0; f_age <= 0; f_rage <= 0; f_seen <= 0; end
        else begin
            if (tf_pop) begin f_frame <= {{{s}'d{ones}, {par}tf0, 1'b0}}; f_age <= 0; end
            else if (tn != 0) f_age <= tt == 1 ? 0 : f_age + 1;
            f_rage <= (rn == 0 || take) ? 0 : f_rage + 1;
            if (take && waiting) f_seen <= 0;
            else if (take && rn != 1) f_seen[{b} - rn] <= sr[1];
        end""".format(nm=n - 1, w=w, bm=bits - 2, b=bits, s=self.p["stops"], ones=(1 << self.p["stops"]) - 1, par=par)

    def _fifo_ok(self, f):
        d = self.p["depth"]
        rows = []
        for k in range(d):
            nxt = "$past({}{})".format(f, k + 1) if k + 1 < d else "8'd0"
            rows.append("({f}{k} == (($past({f}_push) && $past({f}_n) - $past({f}_pop) == {k}) ? $past({f}_in) : $past({f}_pop) ? {x} : $past({f}{k})))"
                        .format(f=f, k=k, x=nxt))  # fmt: skip
        rows.append("{f}_n == $past({f}_n) + $past({f}_push) - $past({f}_pop)".format(f=f))
        return "\n                && ".join(rows)

    def formal(self):
        n, d = self._n(), self.p["depth"]
        bits = 9 + self._par()
        par = {"none": "", "even": " && ^$past(f_seen) == 1'b0", "odd": " && ^$past(f_seen) == 1'b1"}[self.p["parity"]]
        return """        if (f_ok) begin
            p_bit: assert (tn == 0 || tn == $past(tn) || $past(tn) == 0 || $past(f_age) + 1 == tdiv);
            p_tx_fifo: assert ({tf});
            p_rx_fifo: assert ({rf});
            p_over: assert (rx_over == ($past(ends) && $past(fine) && $past(rf_n) == {d} && !$past(rx_re)));
            p_byte: assert (!$past(rf_push) || ($past(rf_in) == $past(f_seen[7:0]) && $past(sr[1]){ppar}));
            c_sent: cover (!tx_busy && $past(tx_busy) && f_frame[1]);
            c_got: cover (rx_valid && rx_data == 8'hFF);
        end
        if (rst_n) begin
            p_rest: assert (tn != 0 || tx);
            p_line: assert (tn == 0 || (tn <= {n} && ts == ((f_frame >> ({n} - tn)) | ~({{{n}{{1'b1}}}} >> ({n} - tn)))));
            p_sample: assert (!take || f_rage + 1 == (waiting ? (rdiv >> 1) : rdiv));
            p_state: assert (tdiv >= 4 && rdiv >= 4 && tt != 0 && rt != 0 && tf_n <= {d} && rf_n <= {d}
                && (tn == 0 || (f_age + tt == tdiv && f_age < tdiv)) && (tn != 0 || &ts)
                && (rn == 0 || (f_rage + rt == (waiting ? (rdiv >> 1) : rdiv) && f_rage < rdiv))
                && rn <= {b} && (!waiting || rn == {b}) && (rn == 0 || waiting || (rs >> (rn - 1)) == f_seen));
        end""".format(tf=self._fifo_ok("tf"), rf=self._fifo_ok("rf"), d=d, n=n, b=bits, ppar=par)

    def guide(self):
        n = self._n()
        return """    reg [7:0] f_t = 0;
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin assume (rst_n == f_past); assume (div == 4); assume (!rx_re); assume (tx_data == 8'h55); assume (tx_we == (f_t == 3));
        assume (rx == !(f_t >= 4 && f_t < 8{even})); end""".format(even=" || f_t >= 40 && f_t < 44" if self.p["parity"] == "even" else "") if n else ""

    def reset(self):
        n = self._n()
        return {"tf": (), "ts": (1 << n) - 1, "tn": 0, "tt": 1, "tdiv": 4, "sr": 3, "rs": 0, "rn": 0, "rt": 1, "rdiv": 4, "wait": 0,
                "rf": (), "over": 0, "bad": 0}  # fmt: skip

    def out(self, s, i):
        return {
            "tx": s["ts"] & 1,
            "tx_full": int(len(s["tf"]) == self.p["depth"]),
            "tx_busy": int(s["tn"] != 0 or len(s["tf"]) > 0),
            "rx_data": s["rf"][0] if s["rf"] else 0,
            "rx_valid": int(len(s["rf"]) > 0),
            "rx_over": s["over"],
            "rx_bad": s["bad"],
        }

    def next(self, s, i):
        d, n, bits = self.p["depth"], self._n(), 9 + self._par()
        div = max(4, i["div"])
        t = dict(s, sr=(s["sr"] << 1 | i["rx"]) & 3, over=0, bad=0)
        tf = list(s["tf"])
        if s["tn"] == 0 and tf:
            v = tf.pop(0)
            frame = v << 1
            if self._par():
                frame |= (bin(v).count("1") + (self.p["parity"] == "odd")) % 2 << 9
            frame |= ((1 << self.p["stops"]) - 1) << (9 + self._par())
            t.update(ts=frame, tn=n, tt=div, tdiv=div)
        elif s["tn"]:
            if s["tt"] != 1:
                t["tt"] = s["tt"] - 1
            else:
                t.update(tt=s["tdiv"], ts=s["ts"] >> 1 | 1 << (n - 1), tn=s["tn"] - 1)
        if i["tx_we"] and len(s["tf"]) < d:
            tf.append(i["tx_data"])
        rf = list(s["rf"])
        if i["rx_re"] and rf:
            rf.pop(0)
        line = s["sr"] >> 1
        if s["rn"] == 0:
            if not line:
                t.update(rn=bits, wait=1, rdiv=div, rt=div >> 1)
        elif s["rt"] != 1:
            t["rt"] = s["rt"] - 1
        else:
            t["rt"] = s["rdiv"]
            if s["wait"]:
                t["wait"] = 0
                if line:
                    t["rn"] = 0
            else:
                t["rn"] = s["rn"] - 1
                if s["rn"] != 1:
                    t["rs"] = s["rs"] >> 1 | line << (bits - 2)
                else:
                    wrong = not line or (self._par() and bin(s["rs"]).count("1") % 2 != (self.p["parity"] == "odd"))
                    if wrong:
                        t["bad"] = 1
                    elif len(rf) < d:
                        rf.append(s["rs"] & 0xFF)
                    else:
                        t["over"] = 1
        t["tf"], t["rf"] = tuple(tf), tuple(rf)
        return t

    def stimulus(self, r, n):
        """自己也当一回对方：按同样的格式往接收线上发，偶尔发错校验、停止位、来个毛刺；两边速度差一点点"""
        top = (1 << self.p["div_bits"]) - 1
        div, line, rate = 4, [], 1.0
        now = {"tx_data": 0, "rx": 1}
        for _ in range(n):
            if not line:
                if r.random() < 0.05:
                    div = min(top, r.choice([0, 3, 4, 5, 8, 13, 15]))
                one = max(4, div)
                x = r.random()
                if x < 0.1:
                    line = [0] * r.randint(1, max(1, one // 2 - 1)) + [1] * one
                elif x < 0.5:
                    v = r.randint(0, 255)
                    bits = [0] + [v >> k & 1 for k in range(8)]
                    if self._par():
                        bits.append((bin(v).count("1") + (self.p["parity"] == "odd") + (r.random() < 0.1)) % 2)
                    bits += [int(r.random() > 0.08)] * self.p["stops"]
                    rate = r.choice([1.0, 1.0, 1.02, 0.98])
                    at = [int(k * one * rate) for k in range(len(bits) + 1)]
                    line = [b for k, b in enumerate(bits) for _ in range(at[k + 1] - at[k])] + [1] * r.choice([0, 0, one, 40])
                else:
                    line = [1] * r.randint(1, 60)
            now["rx"] = line.pop(0)
            if r.random() < 0.2:
                now["tx_data"] = r.randint(0, 255)
            yield dict(now, div=div, tx_we=int(r.random() < 0.02), rx_re=int(r.random() < 0.015))
