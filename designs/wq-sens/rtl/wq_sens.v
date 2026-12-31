// WQ-SENS 传感器串口芯片 WQ-SENS sensor to serial  A
// 示例设计，未流片，未经硅验证 Example design: not taped out, not proven in silicon
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module wq_sens (
    input  wire clk,  // 时钟 50 MHz 50 MHz clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire ssi_data,  // 编码器数据 Encoder data
    output wire ssi_clk,  // 编码器时钟 1 MHz 1 MHz encoder clock
    input  wire pulse,  // 转速脉冲 Speed pulse
    output wire tx,  // 串口发送，1 Mbit/s、8 位、无校验、1 停止位 Serial out, 1 Mbit/s, 8N1
    output wire missed  // 上一帧没发完又来新读数 New reading before the last frame was sent
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire ssi_sck;
    wire [15:0] ssi_q;
    wire ssi_valid;
    wire ssi_busy;
    wire flt_q;
    wire flt_settled;
    wire [23:0] cap_period;
    wire cap_valid;
    wire cap_late;
    wire [7:0] pack_data;
    wire pack_we;
    wire pack_busy;
    wire pack_missed;
    wire uart_tx;
    wire uart_tx_full;
    wire uart_tx_busy;
    wire [7:0] uart_rx_data;
    wire uart_rx_valid;
    wire uart_rx_over;
    wire uart_rx_bad;

    // 复位与时钟节拍 Reset and clock tick
    wq_sens_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SSI 主机 SSI master
    wq_sens_ssi ssi (
        .clk(clk),
        .rst_n(rst_rst_out),
        .start(rst_tick),
        .sdi(ssi_data),
        .half(10'd25),
        .gap(10'd1000),
        .sck(ssi_sck),
        .q(ssi_q),
        .valid(ssi_valid),
        .busy(ssi_busy)
    );

    // 同步与滤波 Synchroniser and glitch filter
    wq_sens_flt flt (
        .clk(clk),
        .rst_n(rst_rst_out),
        .d(pulse),
        .len(4'd9),
        .q(flt_q),
        .settled(flt_settled)
    );

    // 捕获与测频 Period capture
    wq_sens_cap cap (
        .clk(clk),
        .rst_n(rst_rst_out),
        .sig(flt_q),
        .en(1'd1),
        .period(cap_period),
        .valid(cap_valid),
        .late(cap_late)
    );

    // 拆字节发送 Byte sender
    wq_sens_pack pack (
        .clk(clk),
        .rst_n(rst_rst_out),
        .load(ssi_valid),
        .word({ssi_q, cap_period}),
        .full(uart_tx_full),
        .data(pack_data),
        .we(pack_we),
        .busy(pack_busy),
        .missed(pack_missed)
    );

    // 串口 UART
    wq_sens_uart uart (
        .clk(clk),
        .rst_n(rst_rst_out),
        .div(6'd50),
        .rx(1'd1),
        .tx_data(pack_data),
        .tx_we(pack_we),
        .rx_re(1'd0),
        .tx(uart_tx),
        .tx_full(uart_tx_full),
        .tx_busy(uart_tx_busy),
        .rx_data(uart_rx_data),
        .rx_valid(uart_rx_valid),
        .rx_over(uart_rx_over),
        .rx_bad(uart_rx_bad)
    );

    assign ssi_clk = ssi_sck;
    assign tx = uart_tx;
    assign missed = pack_missed;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=5000）
module wq_sens_rst (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    output wire         rst_out,  // 给别的块用的复位，低有效 Reset for the other blocks, active low
    output wire         tick  // 节拍 Tick
);
    reg [1:0] go;     // 1 从低位一级一级传上来
    reg [12:0] cnt;
    assign rst_out = go[1];
    assign tick = rst_out && cnt == 13'd4999;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin go <= 2'd0; cnt <= 13'd0; end
        else begin
            go <= {go[0:0], 1'b1};
            if (rst_out) cnt <= tick ? 13'd0 : cnt + 13'd1;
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
            p_tick: assert (tick == (rst_out && f_gap == 4999) && f_gap <= 4999 && f_gap == cnt && (rst_out || cnt == 0));
            c_free: cover (rst_out);
        end
    end
`endif
endmodule

// SSI 主机 SSI master（bits=16、code=gray、time_bits=10）
module wq_sens_ssi (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         start,  // 启动 Start
    input  wire         sdi,  // 编码器来的数据 Data from the encoder
    input  wire [9:0]   half,  // 半周期几拍 Half period
    input  wire [9:0]   gap,  // 收完等几拍 Rest after a reading
    output wire         sck,  // 给编码器的时钟 Clock to the encoder
    output wire [15:0]  q,  // 读数 Reading
    output wire         valid,  // 有新读数，出一拍 New reading, one clock
    output wire         busy  // 正在读 Reading
);
    localparam [1:0] IDLE = 2'd0, LOW = 2'd1, HIGH = 2'd2, REST = 2'd3;
    reg [1:0] st, sd;          // 状态；数据的两级同步
    reg [9:0] t, half_r;
    reg [5:0] n;               // 已收几位
    reg [15:0] sh, q_r;
    reg valid_r;
    wire [15:0] word;         // 换成二进制
    assign word[0] = ^sh[15:0];
    assign word[1] = ^sh[15:1];
    assign word[2] = ^sh[15:2];
    assign word[3] = ^sh[15:3];
    assign word[4] = ^sh[15:4];
    assign word[5] = ^sh[15:5];
    assign word[6] = ^sh[15:6];
    assign word[7] = ^sh[15:7];
    assign word[8] = ^sh[15:8];
    assign word[9] = ^sh[15:9];
    assign word[10] = ^sh[15:10];
    assign word[11] = ^sh[15:11];
    assign word[12] = ^sh[15:12];
    assign word[13] = ^sh[15:13];
    assign word[14] = ^sh[15:14];
    assign word[15] = ^sh[15:15];
    wire last = t == 10'd1;
    wire [9:0] half_1 = (half == 10'd0) ? 10'd1 : half;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= IDLE; sd <= 2'b00; t <= 10'd1; half_r <= 10'd1; n <= 6'd0; sh <= 16'd0; q_r <= 16'd0; valid_r <= 1'b0;
        end else begin
            sd <= {sd[0], sdi};
            valid_r <= 1'b0;
            if (st == IDLE) begin
                if (start) begin st <= LOW; half_r <= half_1; t <= half_1; n <= 6'd0; end
            end else if (!last) t <= t - 10'd1;
            else case (st)
                LOW: begin st <= HIGH; t <= half_r; end
                HIGH: begin
                    sh <= {sh[14:0], sd[1]};
                    n <= n + 6'd1;
                    if (n == 6'd15) begin st <= REST; t <= (gap == 10'd0) ? 10'd1 : gap; end
                    else begin st <= LOW; t <= half_r; end
                end
                default: begin st <= IDLE; q_r <= word; valid_r <= 1'b1; end
            endcase
        end
    assign sck = st != LOW;
    assign q = q_r;
    assign valid = valid_r;
    assign busy = st != IDLE;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [5:0] f_falls;          // 从外面数：这一次读数时钟降了几下
    reg [10:0] f_low;          // 这一段低电平几拍了
    reg [15:0] f_word;         // 从外面收：第一位放最高
    reg f_was;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_falls <= 0; f_low <= 0; f_word <= 0; f_was <= 1'b1; end
        else begin
            f_was <= sck;
            f_low <= sck ? 0 : f_low + 1;
            if (!busy && start) begin f_falls <= 0; f_word <= 0; end
            else begin
                if (!sck && f_was) f_falls <= f_falls + 1;
                if (st == HIGH && last) f_word[(16 - f_falls) & 15] <= sd[1];
            end
        end
    wire [5:0] f_now = f_falls + (!sck && f_was);
    wire [15:0] f_gray = q ^ (q >> 1);
    always @(posedge clk) begin
        if (f_ok) begin
            p_clocks: assert (!valid || f_now == 16);
            p_low: assert (!(sck && $past(!sck)) || $past(f_low) + 1 == half_r);
            p_code: assert (!valid || f_gray == f_word);
            p_keep: assert (valid || q == $past(q));
            c_done: cover (valid && q != 0);
        end
        if (rst_n) begin
            p_rest: assert (busy || sck);
            p_word: assert (!busy || (n < 16 ? (st != REST && (f_word >> (16 - n)) == (sh & ((33'd1 << n) - 1))) : (st == REST && sh == f_word)));
            p_time: assert (t != 0 && half_r != 0 && (st != LOW || (f_low + t == half_r && f_low < half_r && f_was == (f_low == 0)))
                && (st != HIGH || f_now == n + 1) && (st != LOW || f_now == n + 1)
                && (st != REST || f_now == 16) && (!valid || (st == IDLE && f_now == 16 && sh == f_word))
                && (n == 16 || (f_word & ((33'd1 << (16 - n)) - 1)) == 0 || !busy));
        end
    end
`ifdef GUIDE
    always @* begin assume (rst_n == f_past); assume (start); assume (half == 1); assume (gap == 1); assume (sdi); end
`endif
`endif
endmodule

// 同步与滤波 Synchroniser and glitch filter（ways=1、len_bits=4）
module wq_sens_flt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         d,  // 外面来的信号 Raw inputs
    input  wire [3:0]   len,  // 滤波长度 Filter length
    output wire         q,  // 滤波后的信号 Filtered outputs
    output wire         settled  // 输出已和输入一致 Outputs agree with the inputs
);
    reg [1:0] s0;  // 第 0 路：两级同步
    reg       q0;  // 滤波后
    reg [3:0] c0;  // 已经连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s0 <= 2'b00; q0 <= 1'b0; c0 <= 4'd0; end
        else begin
            s0 <= {s0[0], d};
            if (s0[1] == q0) c0 <= 4'd0;
            else if (c0 >= len) begin q0 <= s0[1]; c0 <= 4'd0; end
            else c0 <= c0 + 4'd1;
        end
    assign q = {q0};
    assign settled = (s0[1] == q0);
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    wire [0:0] f_s0 = {s0[0]}, f_s1 = {s0[1]};
    integer k;
    reg [8:0] f_run [0:0];  // 从外面数：同步后的信号和输出连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) for (k = 0; k <= 0; k = k + 1) f_run[k] <= 9'd0;
        else for (k = 0; k <= 0; k = k + 1)
            f_run[k] <= (f_s1[k] != q && !(f_run[k] >= len)) ? f_run[k] + 9'd1 : 9'd0;
    always @(posedge clk) begin
        if (f_ok) begin
            p_sync: assert (f_s0 == $past(d) && f_s1 == $past(f_s0));
            p_short: assert ((q0 == $past(q0) || ($past(f_run[0]) >= $past(len) && $past(f_s1[0]) != $past(q0))));
            p_follow: assert ((!($past(f_s1[0]) != $past(q0) && $past(f_run[0]) >= $past(len)) || q0 == $past(f_s1[0])));
            c_rise: cover (q0 && !$past(q0) && len != 0);
            c_fall: cover (!q0 && $past(q0) && len != 0);
        end
        if (rst_n) begin
            p_settled: assert (settled == (f_s1 == q));
            p_count: assert (f_run[0] == c0);
        end
    end
`endif
endmodule

// 捕获与测频 Period capture（bits=24）
module wq_sens_cap (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         sig,  // 要量的信号，已滤波 Signal to measure, filtered
    input  wire         en,  // 使能 Enable
    output wire [23:0]  period,  // 周期，几拍 Period in clocks
    output wire         valid,  // 有新结果，出一拍 New result, one clock
    output wire         late  // 隔得太久，出一拍 Gap too long, one clock
);
    reg was, armed, valid_r, late_r;       // 上一拍；已经见过一个沿
    reg [23:0] timer, period_r;
    wire rise = en & sig & ~was;
    wire full = &timer;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            was <= 1'b1; armed <= 1'b0; valid_r <= 1'b0; late_r <= 1'b0; timer <= 24'd0; period_r <= 24'd0;
        end else begin
            was <= sig;
            valid_r <= rise & armed & ~full;
            late_r <= rise & armed & full;
            if (!en) begin armed <= 1'b0; timer <= 24'd0; end
            else if (rise) begin
                armed <= 1'b1; timer <= 24'd1;
                if (armed && !full) period_r <= timer;
            end else if (armed && !full) timer <= timer + 24'd1;
        end
    assign period = period_r;
    assign valid = valid_r;
    assign late = late_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [24:0] f_gap;    // 从外面数：离上个上升沿几拍，多留一位，数到头停住
    reg f_seen;             // 使能以来见过上升沿
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_gap <= 0; f_seen <= 1'b0; end
        else if (!en) begin f_gap <= 0; f_seen <= 1'b0; end
        else if (rise) begin f_gap <= 1; f_seen <= 1'b1; end
        else if (f_seen && !(&f_gap)) f_gap <= f_gap + 1;
    always @(posedge clk) begin
        if (f_ok) begin
            p_true: assert (!valid || (period == $past(f_gap) && $past(f_gap) < 25'd16777215));
            p_late: assert (!($past(rise) && $past(f_seen) && $past(f_gap) >= 25'd16777215) || (late && !valid));
            p_every: assert ((valid || late) == ($past(rise) && $past(f_seen)) && !(valid && late));
            p_keep: assert (valid || period == $past(period));
            c_valid: cover (valid && period > 2);
        end
        if (rst_n) p_count: assert (armed == f_seen && (f_gap >= 25'd16777215 ? full : {1'b0, timer} == f_gap));
    end
`endif
endmodule

// 拆字节发送 Byte sender（bytes=5、head=165）
module wq_sens_pack (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         load,  // 有新数据 New data
    input  wire [39:0]  word,  // 数据 Data
    input  wire         full,  // 串口缓冲满 UART buffer full
    output wire [7:0]   data,  // 这个字节 Byte
    output wire         we,  // 交给串口 Hand over to the UART
    output wire         busy,  // 这一帧还没交完 Frame not finished
    output wire         missed  // 丢了一个新数据，出一拍 New data dropped, one clock
);
    reg [3:0] left;            // 还要交几个字节；头一个是帧头，最后一个是校验和
    reg [39:0] sh;
    reg [7:0] sum;
    reg missed_r;
    wire head = left == 4'd7, tail = left == 4'd1;
    assign busy = left != 4'd0;
    assign we = busy & ~full;
    assign data = head ? 8'hA5 : tail ? sum : sh[39:32];
    assign missed = missed_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin left <= 4'd0; sh <= 40'd0; sum <= 8'd0; missed_r <= 1'b0; end
        else begin
            missed_r <= load & busy;
            if (!busy) begin
                if (load) begin left <= 4'd7; sh <= word; sum <= 8'd0; end
            end else if (we) begin
                left <= left - 4'd1;
                if (!head && !tail) begin sum <= sum + sh[39:32]; sh <= {sh[31:0], 8'd0}; end
            end
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [39:0] f_word;        // 收下的数据
    reg [3:0] f_sent;          // 从外面数：这一帧交了几个
    reg [7:0] f_sum;           // 从外面加：交出去的数据字节之和
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_word <= 0; f_sent <= 0; f_sum <= 0; end
        else if (load && !busy) begin f_word <= word; f_sent <= 0; f_sum <= 0; end
        else if (we) begin
            f_sent <= f_sent + 1;
            if (f_sent != 0 && f_sent != 6) f_sum <= f_sum + data;
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_wait: assert (!($past(busy) && $past(full)) || (busy && data == $past(data)));
            p_missed: assert (missed == ($past(load) && $past(busy)));
            p_total: assert (!($past(busy) && !busy) || f_sent == 7);
            c_done: cover ($past(busy) && !busy && f_word != 0);
        end
        if (rst_n) begin
            p_quiet: assert (busy || !we);
            p_byte: assert (!busy || ((f_sent != 0 || data == 8'hA5) && (f_sent != 1 || data == f_word[39:32]) && (f_sent != 2 || data == f_word[31:24]) && (f_sent != 3 || data == f_word[23:16]) && (f_sent != 4 || data == f_word[15:8]) && (f_sent != 5 || data == f_word[7:0]) && (f_sent != 6 || data == sum)));
            p_sum: assert (!busy || sum == f_sum);
            p_keep: assert (!busy || (left + f_sent == 7 && left <= 7 && (f_sent != 0 || sh == ((f_word << 0) & 40'hFFFFFFFFFF)) && (f_sent != 2 || sh == ((f_word << 8) & 40'hFFFFFFFFFF)) && (f_sent != 3 || sh == ((f_word << 16) & 40'hFFFFFFFFFF)) && (f_sent != 4 || sh == ((f_word << 24) & 40'hFFFFFFFFFF)) && (f_sent != 5 || sh == ((f_word << 32) & 40'hFFFFFFFFFF)) && (f_sent != 6 || sh == ((f_word << 40) & 40'hFFFFFFFFFF))
                && (f_sent != 1 || sh == f_word) && (f_sent != 0 || (sh == f_word && sum == 0))));
        end
    end
`endif
endmodule

// 串口 UART（parity=none、stops=1、depth=2、div_bits=6）
module wq_sens_uart (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [5:0]   div,  // 一位占几拍 Clocks per bit
    input  wire         rx,  // 接收线 Receive line
    output wire         tx,  // 发送线 Transmit line
    input  wire [7:0]   tx_data,  // 要发的字节 Byte to send
    input  wire         tx_we,  // 写入发送缓冲 Write to the transmit buffer
    output wire         tx_full,  // 发送缓冲满 Transmit buffer full
    output wire         tx_busy,  // 还没发完 Still sending
    output wire [7:0]   rx_data,  // 最早收到的字节 Oldest received byte
    output wire         rx_valid,  // 有收到的字节 A received byte is waiting
    input  wire         rx_re,  // 取走一个字节 Take one byte
    output wire         rx_over,  // 接收缓冲满，丢了新来的，出一拍 Receive buffer full, new byte dropped, one clock
    output wire         rx_bad  // 停止位或校验不对，出一拍 Wrong stop or parity bit, one clock
);
    wire [5:0] div_1 = (div < 6'd4) ? 6'd4 : div;

    // ---- 发送缓冲
    wire tf_pop;
    wire tf_push = tx_we & ~tx_full;
    wire [7:0] tf_in = tx_data;
    reg [7:0] tf0, tf1;
    reg [1:0] tf_n;  // 存了几个
    wire [1:0] tf_after = tf_n - {1'd0, tf_pop};  // 取走以后剩几个
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin tf_n <= 2'd0; tf0 <= 8'd0; tf1 <= 8'd0; end
        else begin
            tf_n <= tf_after + {1'd0, tf_push};
            tf0 <= (tf_push && tf_after == 2'd0) ? tf_in : tf_pop ? tf1 : tf0;
            tf1 <= (tf_push && tf_after == 2'd1) ? tf_in : tf_pop ? 8'd0 : tf1;
        end
    assign tx_full = tf_n == 2'd2;

    // ---- 发送
    reg [9:0] ts;            // 整帧，从低位往外送
    reg [3:0] tn;              // 还剩几位
    reg [5:0] tt, tdiv;
    assign tf_pop = tn == 4'd0 && tf_n != 2'd0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ts <= {10{1'b1}}; tn <= 4'd0; tt <= 6'd1; tdiv <= 6'd4; end
        else if (tf_pop) begin ts <= {1'd1, tf0, 1'b0}; tn <= 4'd10; tt <= div_1; tdiv <= div_1; end
        else if (tn != 4'd0) begin
            if (tt != 6'd1) tt <= tt - 6'd1;
            else begin tt <= tdiv; ts <= {1'b1, ts[9:1]}; tn <= tn - 4'd1; end
        end
    assign tx = ts[0];
    assign tx_busy = tn != 4'd0 || tf_n != 2'd0;

    // ---- 接收
    reg [1:0] sr;              // 两级同步
    reg [7:0] rs;            // 收到的位，先到的在低位
    reg [3:0] rn;              // 还要采几位；0 是在等起始位
    reg [5:0] rt, rdiv;
    reg waiting;               // 起始位还没确认
    reg over_r, bad_r;
    wire take = rn != 4'd0 && rt == 6'd1;
    wire ends = take && !waiting && rn == 4'd1;  // 正在采停止位
    wire fine = sr[1] && 1'b1;
    wire rf_push;
    wire rf_pop = rx_re & rx_valid;
    wire [7:0] rf_in = rs[7:0];
    reg [7:0] rf0, rf1;
    reg [1:0] rf_n;  // 存了几个
    wire [1:0] rf_after = rf_n - {1'd0, rf_pop};  // 取走以后剩几个
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin rf_n <= 2'd0; rf0 <= 8'd0; rf1 <= 8'd0; end
        else begin
            rf_n <= rf_after + {1'd0, rf_push};
            rf0 <= (rf_push && rf_after == 2'd0) ? rf_in : rf_pop ? rf1 : rf0;
            rf1 <= (rf_push && rf_after == 2'd1) ? rf_in : rf_pop ? 8'd0 : rf1;
        end
    assign rx_valid = rf_n != 2'd0;
    assign rx_data = rf0;
    wire room = rf_after != 2'd2;
    assign rf_push = ends && fine && room;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            sr <= 2'b11; rs <= 8'd0; rn <= 4'd0; rt <= 6'd1; rdiv <= 6'd4; waiting <= 1'b0; over_r <= 1'b0; bad_r <= 1'b0;
        end else begin
            sr <= {sr[0], rx};
            over_r <= ends && fine && !room;
            bad_r <= ends && !fine;
            if (rn == 4'd0) begin
                if (!sr[1]) begin rn <= 4'd9; waiting <= 1'b1; rdiv <= div_1; rt <= div_1 >> 1; end
            end else if (!take) rt <= rt - 6'd1;
            else begin
                rt <= rdiv;
                if (waiting) begin waiting <= 1'b0; if (sr[1]) rn <= 4'd0; end  // 半位以后又高了：是干扰，不算
                else begin rn <= rn - 4'd1; if (rn != 4'd1) rs <= {sr[1], rs[7:1]}; end
            end
        end
    assign rx_over = over_r;
    assign rx_bad = bad_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [9:0] f_frame;       // 这一帧该发的位
    reg [6:0] f_age, f_rage;  // 这一位发了几拍；离上次采样（或刚开始）几拍
    reg [7:0] f_seen;        // 从外面收：第几次采到的放第几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_frame <= 0; f_age <= 0; f_rage <= 0; f_seen <= 0; end
        else begin
            if (tf_pop) begin f_frame <= {1'd1, tf0, 1'b0}; f_age <= 0; end
            else if (tn != 0) f_age <= tt == 1 ? 0 : f_age + 1;
            f_rage <= (rn == 0 || take) ? 0 : f_rage + 1;
            if (take && waiting) f_seen <= 0;
            else if (take && rn != 1) f_seen[9 - rn] <= sr[1];
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_bit: assert (tn == 0 || tn == $past(tn) || $past(tn) == 0 || $past(f_age) + 1 == tdiv);
            p_tx_fifo: assert ((tf0 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 0) ? $past(tf_in) : $past(tf_pop) ? $past(tf1) : $past(tf0)))
                && (tf1 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 1) ? $past(tf_in) : $past(tf_pop) ? 8'd0 : $past(tf1)))
                && tf_n == $past(tf_n) + $past(tf_push) - $past(tf_pop));
            p_rx_fifo: assert ((rf0 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 0) ? $past(rf_in) : $past(rf_pop) ? $past(rf1) : $past(rf0)))
                && (rf1 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 1) ? $past(rf_in) : $past(rf_pop) ? 8'd0 : $past(rf1)))
                && rf_n == $past(rf_n) + $past(rf_push) - $past(rf_pop));
            p_over: assert (rx_over == ($past(ends) && $past(fine) && $past(rf_n) == 2 && !$past(rx_re)));
            p_byte: assert (!$past(rf_push) || ($past(rf_in) == $past(f_seen[7:0]) && $past(sr[1])));
            c_sent: cover (!tx_busy && $past(tx_busy) && f_frame[1]);
            c_got: cover (rx_valid && rx_data == 8'hFF);
        end
        if (rst_n) begin
            p_rest: assert (tn != 0 || tx);
            p_line: assert (tn == 0 || (tn <= 10 && ts == ((f_frame >> (10 - tn)) | ~({10{1'b1}} >> (10 - tn)))));
            p_sample: assert (!take || f_rage + 1 == (waiting ? (rdiv >> 1) : rdiv));
            p_state: assert (tdiv >= 4 && rdiv >= 4 && tt != 0 && rt != 0 && tf_n <= 2 && rf_n <= 2
                && (tn == 0 || (f_age + tt == tdiv && f_age < tdiv)) && (tn != 0 || &ts)
                && (rn == 0 || (f_rage + rt == (waiting ? (rdiv >> 1) : rdiv) && f_rage < rdiv))
                && rn <= 9 && (!waiting || rn == 9) && (rn == 0 || waiting || (rs >> (rn - 1)) == f_seen));
        end
    end
`ifdef GUIDE
    reg [7:0] f_t = 0;
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin assume (rst_n == f_past); assume (div == 4); assume (!rx_re); assume (tx_data == 8'h55); assume (tx_we == (f_t == 3));
        assume (rx == !(f_t >= 4 && f_t < 8)); end
`endif
`endif
endmodule

`default_nettype wire
