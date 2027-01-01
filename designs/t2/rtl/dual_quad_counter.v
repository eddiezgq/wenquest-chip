// 两路正交编码器计数芯片 Dual quadrature encoder counter  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module dual_quad_counter (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire scl,  // I²C 时钟线 I²C clock
    input  wire sda,  // I²C 数据线输入 I²C data input
    output wire sda_low,  // 为 1 时把数据线拉低（外接开漏管） 1 pulls SDA low (through an external open-drain transistor)
    input  wire a0,  // 第 0 路编码器 A 相 Encoder 0 phase A
    input  wire b0,  // 第 0 路编码器 B 相 Encoder 0 phase B
    input  wire a1,  // 第 1 路编码器 A 相 Encoder 1 phase A
    input  wire b1  // 第 1 路编码器 B 相 Encoder 1 phase B
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire i2c_sda_low;
    wire [6:0] i2c_raddr;
    wire i2c_we;
    wire [6:0] i2c_waddr;
    wire [31:0] i2c_wdata;
    wire [3:0] flt_q;
    wire flt_settled;
    wire dec0_step;
    wire dec0_up;
    wire dec0_lost;
    wire dec0_index;
    wire dec0_clear;
    wire dec0_dir;
    wire dec1_step;
    wire dec1_up;
    wire dec1_lost;
    wire dec1_index;
    wire dec1_clear;
    wire dec1_dir;
    wire [23:0] cnt0_q;
    wire [23:0] cnt0_marked;
    wire [23:0] cnt1_q;
    wire [23:0] cnt1_marked;
    wire [31:0] regs_rdata;
    wire regs_ctrl_clear0;
    wire regs_ctrl_clear1;

    // 复位与时钟节拍 Reset and clock tick
    dual_quad_counter_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // I²C 从机 I2C slave
    dual_quad_counter_i2c i2c (
        .clk(clk),
        .rst_n(rst_rst_out),
        .scl(scl),
        .sda(sda),
        .rdata(regs_rdata),
        .sda_low(i2c_sda_low),
        .raddr(i2c_raddr),
        .we(i2c_we),
        .waddr(i2c_waddr),
        .wdata(i2c_wdata)
    );

    // 同步与滤波 Synchroniser and glitch filter
    dual_quad_counter_flt flt (
        .clk(clk),
        .rst_n(rst_rst_out),
        .d({b1, a1, b0, a0}),
        .len(4'd5),
        .q(flt_q),
        .settled(flt_settled)
    );

    // 正交解码 Quadrature decoder
    dual_quad_counter_dec0 dec0 (
        .clk(clk),
        .rst_n(rst_rst_out),
        .a(flt_q[0]),
        .b(flt_q[1]),
        .z(1'd0),
        .settled(flt_settled),
        .en(1'd1),
        .inv(1'd0),
        .clear_on_index(1'd0),
        .step(dec0_step),
        .up(dec0_up),
        .lost(dec0_lost),
        .index(dec0_index),
        .clear(dec0_clear),
        .dir(dec0_dir)
    );

    // 正交解码 Quadrature decoder
    dual_quad_counter_dec1 dec1 (
        .clk(clk),
        .rst_n(rst_rst_out),
        .a(flt_q[2]),
        .b(flt_q[3]),
        .z(1'd0),
        .settled(flt_settled),
        .en(1'd1),
        .inv(1'd0),
        .clear_on_index(1'd0),
        .step(dec1_step),
        .up(dec1_up),
        .lost(dec1_lost),
        .index(dec1_index),
        .clear(dec1_clear),
        .dir(dec1_dir)
    );

    // 加减计数器 Up/down counter
    dual_quad_counter_cnt0 cnt0 (
        .clk(clk),
        .rst_n(rst_rst_out),
        .step(dec0_step),
        .up(dec0_up),
        .clear(regs_ctrl_clear0),
        .load(1'd0),
        .din(24'd0),
        .mark(1'd0),
        .q(cnt0_q),
        .marked(cnt0_marked)
    );

    // 加减计数器 Up/down counter
    dual_quad_counter_cnt1 cnt1 (
        .clk(clk),
        .rst_n(rst_rst_out),
        .step(dec1_step),
        .up(dec1_up),
        .clear(regs_ctrl_clear1),
        .load(1'd0),
        .din(24'd0),
        .mark(1'd0),
        .q(cnt1_q),
        .marked(cnt1_marked)
    );

    // 寄存器表 Register table
    dual_quad_counter_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(i2c_raddr),
        .we(i2c_we),
        .waddr(i2c_waddr),
        .wdata(i2c_wdata),
        .count0_value(cnt0_q),
        .count1_value(cnt1_q),
        .rdata(regs_rdata),
        .ctrl_clear0(regs_ctrl_clear0),
        .ctrl_clear1(regs_ctrl_clear1)
    );

    assign sda_low = i2c_sda_low;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module dual_quad_counter_rst (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    output wire         rst_out,  // 给别的块用的复位，低有效 Reset for the other blocks, active low
    output wire         tick  // 节拍 Tick
);
    reg [1:0] go;     // 1 从低位一级一级传上来
    reg [0:0] cnt;
    assign rst_out = go[1];
    assign tick = rst_out && cnt == 1'd0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin go <= 2'd0; cnt <= 1'd0; end
        else begin
            go <= {go[0:0], 1'b1};
            if (rst_out) cnt <= tick ? 1'd0 : cnt + 1'd1;
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [2:0] f_free;    // 放开以后过了几拍
    reg [17:0] f_gap;    // 上个节拍以后（或刚放开以后）过了几拍
    reg f_ticked = 1'b0;
    always @(posedge clk) if (tick) f_ticked <= 1'b1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_free <= 0; f_gap <= 0; end
        else begin
            if (f_free != 3'd7) f_free <= f_free + 3'd1;
            if (rst_out) f_gap <= tick ? 0 : f_gap + 1;
        end
    always @(posedge clk) begin
        p_now: assert (rst_n || (!rst_out && !tick));
        if (rst_n) begin
            p_late: assert (rst_out == (f_free >= 2) && go[0] == (f_free > 0) && go[1] == (f_free > 1));
            p_tick: assert (tick == (rst_out && f_gap == 0) && f_gap <= 0 && f_gap == cnt && (rst_out || cnt == 0));
            c_free: cover (rst_out);
            c_tick: cover (tick && f_ticked);
        end
    end
`endif
endmodule

// I²C 从机 I2C slave（address=64、data_bits=32）
module dual_quad_counter_i2c (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         scl,  // I²C 时钟线 I2C clock line
    input  wire         sda,  // I²C 数据线 I2C data line
    output wire         sda_low,  // 1：把数据线拉低 1 = pull the data line low
    output wire [6:0]   raddr,  // 要读的寄存器 Register to read
    input  wire [31:0]  rdata,  // 那个寄存器的值 Its value
    output wire         we,  // 写寄存器 Write a register
    output wire [6:0]   waddr,  // 写哪个 Which one
    output wire [31:0]  wdata  // 写什么 What to write
);
    localparam [2:0] IDLE = 3'd0, ADDR = 3'd1, REG = 3'd2, WR = 3'd3, RD = 3'd4, ACK = 3'd5, MACK = 3'd6;
    reg [2:0] c, d;            // 时钟线、数据线：两级同步，再留上一拍
    wire up = c[1] & ~c[2], dn = ~c[1] & c[2];
    wire begins = c[1] & c[2] & ~d[1] & d[2], ends = c[1] & c[2] & d[1] & ~d[2];
    reg [2:0] st, then_;       // 状态；应答完去哪
    reg [3:0] n;               // 这个字节走了几位
    reg [1:0] k;               // 这个数据走了几个字节
    reg [7:0] sh;
    reg [31:0] word;
    reg [6:0] ptr;             // 寄存器号
    reg low, more;             // 拉低数据线；主机还要
    wire full = dn && n == 4'd8;
    wire last = k == 2'd3;
    wire stay = !begins && !ends;
    wire [31:0] word_in = {word[23:0], sh};
    assign sda_low = low;
    assign raddr = (st == MACK) ? ptr + 7'd1 : ptr;
    assign we = stay && st == WR && full && last;
    assign waddr = ptr;
    assign wdata = word_in;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            c <= 3'b111; d <= 3'b111; st <= IDLE; then_ <= IDLE; n <= 4'd0; k <= 2'd0; sh <= 8'd0; word <= 32'd0;
            ptr <= 7'd0; low <= 1'b0; more <= 1'b0;
        end else begin
            c <= {c[1:0], scl}; d <= {d[1:0], sda};
            if (begins) begin st <= ADDR; n <= 4'd0; low <= 1'b0; sh <= 8'd0; end
            else if (ends) begin st <= IDLE; low <= 1'b0; end
            else case (st)
                ADDR, REG, WR: begin
                    if (up && n != 4'd8) begin sh <= {sh[6:0], d[1]}; n <= n + 4'd1; end
                    if (full) begin
                        n <= 4'd0; st <= ACK; low <= 1'b1;
                        case (st)
                            ADDR: if (sh[7:1] == 7'h40) then_ <= sh[0] ? RD : REG;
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
                    if (then_ == RD) begin word <= rdata; low <= ~rdata[31]; k <= 2'd0; end
                end
                RD: begin
                    if (up && n != 4'd8) n <= n + 4'd1;
                    if (full) begin low <= 1'b0; st <= MACK; more <= 1'b0; end
                    else if (dn && n != 4'd0) begin word <= {word[30:0], 1'b0}; low <= ~word[30]; end
                end
                MACK: begin
                    if (up) more <= ~d[1];
                    if (dn) begin
                        n <= 4'd0;
                        if (!more) st <= IDLE;
                        else begin
                            st <= RD;
                            if (last) begin k <= 2'd0; ptr <= ptr + 7'd1; word <= rdata; low <= ~rdata[31]; end
                            else begin k <= k + 2'd1; word <= {word[30:0], 1'b0}; low <= ~word[30]; end
                        end
                    end
                end
                default: ;
            endcase
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [3:0] f_cnt;           // 从外面数：起始以后头八位
    reg [7:0] f_byte;
    reg f_live;                // 起始以后，还没停止
    reg [31:0] f_line;        // 收数据时线上来的位（不含应答）
    reg [5:0] f_got;           // 其中属于这个数据的有几位
    reg [31:0] f_snap;        // 装入那一拍的 rdata
    reg [5:0] f_moved;         // 已经往外移了几位
    wire f_me = f_live && f_cnt == 4'd8 && f_byte[7:1] == 7'h40;
    wire f_load = stay && dn && ((st == ACK && then_ == RD) || (st == MACK && more && last));
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_cnt <= 0; f_byte <= 0; f_live <= 1'b0; f_line <= 0; f_got <= 0; f_snap <= 0; f_moved <= 0; end
        else begin
            if (begins) begin f_cnt <= 0; f_byte <= 0; f_live <= 1'b1; end
            else if (ends) f_live <= 1'b0;
            else if (f_live && up && f_cnt != 8) begin f_byte <= {f_byte[6:0], d[1]}; f_cnt <= f_cnt + 1; end
            if (stay && st == WR && up && n != 8) begin f_line <= {f_line[30:0], d[1]}; f_got <= f_got + 1; end
            if (we || (stay && st == REG)) f_got <= 0;
            if (f_load) begin f_snap <= rdata; f_moved <= 0; end
            else if (stay && dn && ((st == RD && n != 0 && n != 8) || (st == MACK && more))) f_moved <= f_moved + 1;
        end
    wire f_hear = st == WR || (st == ACK && then_ == WR);   // 正在收数据
    wire f_talk = st == RD || st == MACK;                    // 正在送数据
    wire [31:0] f_whole = {word[23:0], sh};
    always @(posedge clk) begin
        if (f_ok) begin
            p_free: assert (!$past(begins || ends) || !sda_low);
            p_calm: assert (sda_low == $past(sda_low) || $past(dn || begins || ends));
            p_idle: assert (!$past(ends) || $past(begins) || st == IDLE);
            c_write: cover (we);
            c_read: cover (st == MACK && $past(st) == RD);
        end
        if (rst_n) begin
            p_polite: assert ((!sda_low && !we && st != ACK && st != REG && !f_hear && !f_talk) || f_me);
            p_write: assert (!we || (wdata == f_line && f_got == 32));
            p_read: assert (!f_talk || (word == (f_snap << f_moved) && (st == MACK ? !sda_low : sda_low == !(f_snap[(32 - 1 - f_moved) & 31]))));
            p_address: assert (st != ADDR || (f_live && f_cnt == n && f_byte == sh));
            p_state: assert (n <= 8 && k <= 3 && st != 3'd7 && (then_ == IDLE || then_ == REG || then_ == WR || then_ == RD)
                && (st != ACK || (then_ != IDLE && n == 0 && low)) && (st == ACK || st == RD || !low)
                && (st != WR || (f_got == 8 * k + n && (n == 0 || (sh & ((9'd1 << n) - 1)) == (f_line & ((33'd1 << n) - 1)))))
                && (!f_hear || st == WR || f_got == 8 * k) && (st != REG || f_got == 0 || n == 0)
                && (st != WR || ((f_line >> n) & ((33'd1 << (8 * k)) - 1)) == (word & ((33'd1 << (8 * k)) - 1)))
                && (!(st == ACK && then_ == WR) || (f_line & ((33'd1 << (8 * k)) - 1)) == (word & ((33'd1 << (8 * k)) - 1)))
                && (!f_talk || f_moved == 8 * k + (st == MACK ? 7 : n == 0 ? 0 : c[2] ? n - 1 : n))
                // 时钟线的高低和走到第几位对得上：刚进来是低，收满八位是高
                && (!(st == REG || st == WR || st == RD) || ((n != 0 || !c[2]) && (n != 8 || c[2]))) && (st != ADDR || n != 8 || c[2])
                && (st != MACK || n == 8) && (st != WR || then_ == WR));
        end
    end
`ifdef GUIDE
    reg [9:0] f_t = 0;
    (* anyconst *) reg f_rw;
    wire [0:53] f_say = {1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, f_rw, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1};
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin
        assume (rst_n == f_past);
        assume (scl == (f_t[1] || f_t < 8));
        assume (sda == (f_t < 6 ? 1'b1 : f_t < 8 ? 1'b0 : f_t < 224 ? f_say[(f_t - 8) >> 2] : 1'b1));
    end
`endif
`endif
endmodule

// 同步与滤波 Synchroniser and glitch filter（ways=4、len_bits=4）
module dual_quad_counter_flt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [3:0]   d,  // 外面来的信号 Raw inputs
    input  wire [3:0]   len,  // 滤波长度 Filter length
    output wire [3:0]   q,  // 滤波后的信号 Filtered outputs
    output wire         settled  // 输出已和输入一致 Outputs agree with the inputs
);
    reg [1:0] s0;  // 第 0 路：两级同步
    reg       q0;  // 滤波后
    reg [3:0] c0;  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s0 <= 2'b00; q0 <= 1'b0; c0 <= 4'd0; end
        else begin
            s0 <= {s0[0], d[0]};
            if (s0[1] == q0) c0 <= 4'd0;
            else if (c0 >= len) begin q0 <= s0[1]; c0 <= 4'd0; end
            else c0 <= c0 + 4'd1;
        end

    reg [1:0] s1;  // 第 1 路：两级同步
    reg       q1;  // 滤波后
    reg [3:0] c1;  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s1 <= 2'b00; q1 <= 1'b0; c1 <= 4'd0; end
        else begin
            s1 <= {s1[0], d[1]};
            if (s1[1] == q1) c1 <= 4'd0;
            else if (c1 >= len) begin q1 <= s1[1]; c1 <= 4'd0; end
            else c1 <= c1 + 4'd1;
        end

    reg [1:0] s2;  // 第 2 路：两级同步
    reg       q2;  // 滤波后
    reg [3:0] c2;  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s2 <= 2'b00; q2 <= 1'b0; c2 <= 4'd0; end
        else begin
            s2 <= {s2[0], d[2]};
            if (s2[1] == q2) c2 <= 4'd0;
            else if (c2 >= len) begin q2 <= s2[1]; c2 <= 4'd0; end
            else c2 <= c2 + 4'd1;
        end

    reg [1:0] s3;  // 第 3 路：两级同步
    reg       q3;  // 滤波后
    reg [3:0] c3;  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s3 <= 2'b00; q3 <= 1'b0; c3 <= 4'd0; end
        else begin
            s3 <= {s3[0], d[3]};
            if (s3[1] == q3) c3 <= 4'd0;
            else if (c3 >= len) begin q3 <= s3[1]; c3 <= 4'd0; end
            else c3 <= c3 + 4'd1;
        end
    assign q = {q3, q2, q1, q0};
    assign settled = (s3[1] == q3) & (s2[1] == q2) & (s1[1] == q1) & (s0[1] == q0);
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    wire [3:0] f_s0 = {s3[0], s2[0], s1[0], s0[0]}, f_s1 = {s3[1], s2[1], s1[1], s0[1]};
    integer k;
    reg [8:0] f_run [0:3];  // 从外面数：同步后的信号和输出连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) for (k = 0; k <= 3; k = k + 1) f_run[k] <= 9'd0;
        else for (k = 0; k <= 3; k = k + 1)
            f_run[k] <= (f_s1[k] != q[k] && !(f_run[k] >= len)) ? f_run[k] + 9'd1 : 9'd0;
    always @(posedge clk) begin
        if (f_ok) begin
            p_sync: assert (f_s0 == $past(d) && f_s1 == $past(f_s0));
            p_short: assert ((q0 == $past(q0) || ($past(f_run[0]) >= $past(len) && $past(f_s1[0]) != $past(q0)))
                && (q1 == $past(q1) || ($past(f_run[1]) >= $past(len) && $past(f_s1[1]) != $past(q1)))
                && (q2 == $past(q2) || ($past(f_run[2]) >= $past(len) && $past(f_s1[2]) != $past(q2)))
                && (q3 == $past(q3) || ($past(f_run[3]) >= $past(len) && $past(f_s1[3]) != $past(q3))));
            p_follow: assert ((!($past(f_s1[0]) != $past(q0) && $past(f_run[0]) >= $past(len)) || q0 == $past(f_s1[0]))
                && (!($past(f_s1[1]) != $past(q1) && $past(f_run[1]) >= $past(len)) || q1 == $past(f_s1[1]))
                && (!($past(f_s1[2]) != $past(q2) && $past(f_run[2]) >= $past(len)) || q2 == $past(f_s1[2]))
                && (!($past(f_s1[3]) != $past(q3) && $past(f_run[3]) >= $past(len)) || q3 == $past(f_s1[3])));
            c_rise: cover (q0 && !$past(q0) && len != 0);
            c_fall: cover (!q0 && $past(q0) && len != 0);
        end
        if (rst_n) begin
            p_settled: assert (settled == (f_s1 == q));
            p_count: assert (f_run[0] == c0 && f_run[1] == c1 && f_run[2] == c2 && f_run[3] == c3);
        end
    end
`endif
endmodule

// 正交解码 Quadrature decoder（times=4）
module dual_quad_counter_dec0 (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         a,  // A 相，已滤波 Phase A, filtered
    input  wire         b,  // B 相，已滤波 Phase B, filtered
    input  wire         z,  // Z 相，已滤波 Index, filtered
    input  wire         settled,  // 滤波已稳定，复位后等它才开始 Filter has settled; decoding starts after this
    input  wire         en,  // 计数使能 Count enable
    input  wire         inv,  // 方向取反 Invert direction
    input  wire         clear_on_index,  // Z 相脉冲时清零 Clear on index
    output wire         step,  // 走一步 One step
    output wire         up,  // 这一步是正转 This step is forward
    output wire         lost,  // 丢步：两相同时跳变 Lost step: both phases changed
    output wire         index,  // Z 相上升沿 Rising edge of the index
    output wire         clear,  // 该清零了 Clear now
    output wire         dir  // 最近一步的方向，1 是正转 Direction of the last step, 1 = forward
);
    reg pa, pb, pz;    // 上一拍
    reg [1:0] boot;    // 复位后等同步器填满
    reg armed;         // 已对齐，开始解码
    reg dir_q;
    wire da = armed & (a ^ pa), db = armed & (b ^ pb);
    assign step = en & (da ^ db);
    assign up = (step & ((da & (a ^ b)) | (db & ~(a ^ b)))) ^ inv;
    assign lost = en & da & db;
    assign index = armed & z & ~pz;
    assign clear = index & clear_on_index & en;
    assign dir = dir_q;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin pa <= 1'b0; pb <= 1'b0; pz <= 1'b0; boot <= 2'd0; armed <= 1'b0; dir_q <= 1'b1; end
        else begin
            pa <= a; pb <= b; pz <= z;
            if (boot != 2'd3) boot <= boot + 2'd1;
            else if (!armed && settled) armed <= 1'b1;
            if (step) dir_q <= up;
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    // 相位编号：00→0、10→1、11→2、01→3，走一格就是加一或减一
    wire [1:0] f_now = {b, a ^ b}, f_was = {pb, pa ^ pb};
    wire [1:0] f_move = f_now - f_was;
    always @(posedge clk) begin
        if (f_ok) begin
            p_one: assert (!step || ((a != $past(a)) ^ (b != $past(b))));
            p_way: assert (!step || (up ^ inv) == (f_move == 2'd1));
            p_lost: assert (!(armed && en && a != $past(a) && b != $past(b)) || (lost && !step));
            p_quiet: assert (!(a == $past(a) && b == $past(b)) || (!step && !lost));
            p_off: assert (en || (!step && !lost && !clear));
            p_every: assert (!(armed && en && f_move[0]) || step);
            p_index: assert (index == (armed && z && !$past(z)));
            p_dir: assert (dir == ($past(step) ? $past(up) : $past(dir)));
            c_up: cover (step && up && !inv);
            c_down: cover (step && !up && !inv);
            c_lost: cover (lost);
            c_index: cover (clear);
        end
        if (rst_n) p_boot: assert (armed || (!step && !lost && !index && !clear));
    end
`endif
endmodule

// 正交解码 Quadrature decoder（times=4）
module dual_quad_counter_dec1 (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         a,  // A 相，已滤波 Phase A, filtered
    input  wire         b,  // B 相，已滤波 Phase B, filtered
    input  wire         z,  // Z 相，已滤波 Index, filtered
    input  wire         settled,  // 滤波已稳定，复位后等它才开始 Filter has settled; decoding starts after this
    input  wire         en,  // 计数使能 Count enable
    input  wire         inv,  // 方向取反 Invert direction
    input  wire         clear_on_index,  // Z 相脉冲时清零 Clear on index
    output wire         step,  // 走一步 One step
    output wire         up,  // 这一步是正转 This step is forward
    output wire         lost,  // 丢步：两相同时跳变 Lost step: both phases changed
    output wire         index,  // Z 相上升沿 Rising edge of the index
    output wire         clear,  // 该清零了 Clear now
    output wire         dir  // 最近一步的方向，1 是正转 Direction of the last step, 1 = forward
);
    reg pa, pb, pz;    // 上一拍
    reg [1:0] boot;    // 复位后等同步器填满
    reg armed;         // 已对齐，开始解码
    reg dir_q;
    wire da = armed & (a ^ pa), db = armed & (b ^ pb);
    assign step = en & (da ^ db);
    assign up = (step & ((da & (a ^ b)) | (db & ~(a ^ b)))) ^ inv;
    assign lost = en & da & db;
    assign index = armed & z & ~pz;
    assign clear = index & clear_on_index & en;
    assign dir = dir_q;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin pa <= 1'b0; pb <= 1'b0; pz <= 1'b0; boot <= 2'd0; armed <= 1'b0; dir_q <= 1'b1; end
        else begin
            pa <= a; pb <= b; pz <= z;
            if (boot != 2'd3) boot <= boot + 2'd1;
            else if (!armed && settled) armed <= 1'b1;
            if (step) dir_q <= up;
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    // 相位编号：00→0、10→1、11→2、01→3，走一格就是加一或减一
    wire [1:0] f_now = {b, a ^ b}, f_was = {pb, pa ^ pb};
    wire [1:0] f_move = f_now - f_was;
    always @(posedge clk) begin
        if (f_ok) begin
            p_one: assert (!step || ((a != $past(a)) ^ (b != $past(b))));
            p_way: assert (!step || (up ^ inv) == (f_move == 2'd1));
            p_lost: assert (!(armed && en && a != $past(a) && b != $past(b)) || (lost && !step));
            p_quiet: assert (!(a == $past(a) && b == $past(b)) || (!step && !lost));
            p_off: assert (en || (!step && !lost && !clear));
            p_every: assert (!(armed && en && f_move[0]) || step);
            p_index: assert (index == (armed && z && !$past(z)));
            p_dir: assert (dir == ($past(step) ? $past(up) : $past(dir)));
            c_up: cover (step && up && !inv);
            c_down: cover (step && !up && !inv);
            c_lost: cover (lost);
            c_index: cover (clear);
        end
        if (rst_n) p_boot: assert (armed || (!step && !lost && !index && !clear));
    end
`endif
endmodule

// 加减计数器 Up/down counter（bits=24、at_end=wrap）
module dual_quad_counter_cnt0 (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         step,  // 走一步 One step
    input  wire         up,  // 1 加，0 减 1 = up, 0 = down
    input  wire         clear,  // 清零 Clear
    input  wire         load,  // 置数 Load
    input  wire [23:0]  din,  // 置成多少 Value to load
    input  wire         mark,  // 锁存这一刻的计数 Latch the count now
    output wire [23:0]  q,  // 计数 Count
    output wire [23:0]  marked  // 锁存下来的计数 Latched count
);
    reg [23:0] q_r, mark_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q_r <= 24'd0; mark_r <= 24'd0; end
        else begin
            if (load) q_r <= din;
            else if (clear) q_r <= 24'd0;
            else if (step) q_r <= q_r + (up ? 24'd1 : {24{1'b1}});  // 一个加法器加 ±1
            if (mark) mark_r <= q_r;
        end
    assign q = q_r;
    assign marked = mark_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_load: assert (!$past(load) || q == $past(din));
            if (!$past(load)) begin
                p_clear: assert (!$past(clear) || q == 0);
                if (!$past(clear)) begin
                    p_hold: assert ($past(step) || q == $past(q));
                    if ($past(step) && $past(q) == ($past(up) ? {24{1'b1}} : 24'd0)) p_end: assert (q == ($past(up) ? 24'd0 : {24{1'b1}}));
                    else if ($past(step)) p_step: assert ($past(up) ? q == $past(q) + 24'd1 : q == $past(q) - 24'd1);
                end
            end
            p_mark: assert (marked == ($past(mark) ? $past(q) : $past(marked)));
            c_top: cover (&q && !$past(load) && $past(step));
            c_zero: cover (q == 0 && !$past(load) && !$past(clear) && $past(step));
        end
    end
`endif
endmodule

// 加减计数器 Up/down counter（bits=24、at_end=wrap）
module dual_quad_counter_cnt1 (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         step,  // 走一步 One step
    input  wire         up,  // 1 加，0 减 1 = up, 0 = down
    input  wire         clear,  // 清零 Clear
    input  wire         load,  // 置数 Load
    input  wire [23:0]  din,  // 置成多少 Value to load
    input  wire         mark,  // 锁存这一刻的计数 Latch the count now
    output wire [23:0]  q,  // 计数 Count
    output wire [23:0]  marked  // 锁存下来的计数 Latched count
);
    reg [23:0] q_r, mark_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q_r <= 24'd0; mark_r <= 24'd0; end
        else begin
            if (load) q_r <= din;
            else if (clear) q_r <= 24'd0;
            else if (step) q_r <= q_r + (up ? 24'd1 : {24{1'b1}});  // 一个加法器加 ±1
            if (mark) mark_r <= q_r;
        end
    assign q = q_r;
    assign marked = mark_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_load: assert (!$past(load) || q == $past(din));
            if (!$past(load)) begin
                p_clear: assert (!$past(clear) || q == 0);
                if (!$past(clear)) begin
                    p_hold: assert ($past(step) || q == $past(q));
                    if ($past(step) && $past(q) == ($past(up) ? {24{1'b1}} : 24'd0)) p_end: assert (q == ($past(up) ? 24'd0 : {24{1'b1}}));
                    else if ($past(step)) p_step: assert ($past(up) ? q == $past(q) + 24'd1 : q == $past(q) - 24'd1);
                end
            end
            p_mark: assert (marked == ($past(mark) ? $past(q) : $past(marked)));
            c_top: cover (&q && !$past(load) && $past(step));
            c_zero: cover (q == 0 && !$past(load) && !$past(clear) && $past(step));
        end
    end
`endif
endmodule

// 寄存器表 Register table（data_bits=32）
module dual_quad_counter_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [31:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [31:0]  wdata,  // 写什么 What to write
    input  wire [23:0]  count0_value,  // 第 0 路计数 Encoder 0 count
    input  wire [23:0]  count1_value,  // 第 1 路计数 Encoder 1 count
    output wire         ctrl_clear0,  // 写 1 清零第 0 路 Write 1 to clear count 0
    output wire         ctrl_clear1  // 写 1 清零第 1 路 Write 1 to clear count 1
);
    reg [31:0] rd;
    always @* case (raddr)
        7'h00: rd = {8'd0, count0_value};
        7'h01: rd = {8'd0, count1_value};
        7'h02: rd = {30'd0, 1'd0, 1'd0};
        default: rd = 32'd0;
    endcase
    assign rdata = rd;
    assign ctrl_clear0 = (we && waddr == 7'h02) ? wdata[0] : 1'd0;
    assign ctrl_clear1 = (we && waddr == 7'h02) ? wdata[1] : 1'd0;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
        end
        if (rst_n) begin
            p_ctrl_clear0: assert (ctrl_clear0 == ((we && waddr == 7'd2) ? wdata[0] : 1'd0));
            p_ctrl_clear1: assert (ctrl_clear1 == ((we && waddr == 7'd2) ? wdata[1] : 1'd0));
            p_read: assert ((raddr != 7'd0 || rdata == {8'd0, count0_value}) && (raddr != 7'd1 || rdata == {8'd0, count1_value}) && (raddr != 7'd2 || rdata == {30'd0, 1'd0, 1'd0}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || raddr == 7'd2 || rdata == 32'd0);
        end
    end
`endif
endmodule

`default_nettype wire
