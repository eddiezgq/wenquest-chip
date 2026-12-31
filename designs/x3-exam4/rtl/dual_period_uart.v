// 两路脉冲周期测量芯片 Dual pulse period meter  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module dual_period_uart (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire pulse_a,  // A 路脉冲 Pulse input A
    input  wire pulse_b,  // B 路脉冲 Pulse input B
    output wire tx  // 串口发送 UART transmit
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire [1:0] flt_q;
    wire flt_settled;
    wire [23:0] cap_a_period;
    wire cap_a_valid;
    wire cap_a_late;
    wire [23:0] cap_b_period;
    wire cap_b_valid;
    wire cap_b_late;
    wire [23:0] hold_a_q;
    wire [23:0] hold_a_marked;
    wire [23:0] hold_b_q;
    wire [23:0] hold_b_marked;
    wire [7:0] send_data;
    wire send_we;
    wire send_busy;
    wire send_missed;
    wire uart_tx;
    wire uart_tx_full;
    wire uart_tx_busy;
    wire [7:0] uart_rx_data;
    wire uart_rx_valid;
    wire uart_rx_over;
    wire uart_rx_bad;

    // 复位与时钟节拍 Reset and clock tick
    dual_period_uart_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // 同步与滤波 Synchroniser and glitch filter
    dual_period_uart_flt flt (
        .clk(clk),
        .rst_n(rst_rst_out),
        .d({pulse_b, pulse_a}),
        .len(4'd5),
        .q(flt_q),
        .settled(flt_settled)
    );

    // 捕获与测频 Period capture
    dual_period_uart_cap_a cap_a (
        .clk(clk),
        .rst_n(rst_rst_out),
        .sig(flt_q[0]),
        .en(1'd1),
        .period(cap_a_period),
        .valid(cap_a_valid),
        .late(cap_a_late)
    );

    // 捕获与测频 Period capture
    dual_period_uart_cap_b cap_b (
        .clk(clk),
        .rst_n(rst_rst_out),
        .sig(flt_q[1]),
        .en(1'd1),
        .period(cap_b_period),
        .valid(cap_b_valid),
        .late(cap_b_late)
    );

    // 加减计数器 Up/down counter
    dual_period_uart_hold_a hold_a (
        .clk(clk),
        .rst_n(rst_rst_out),
        .step(1'd0),
        .up(1'd1),
        .clear(cap_a_late),
        .load(cap_a_valid),
        .din(cap_a_period),
        .mark(1'd0),
        .q(hold_a_q),
        .marked(hold_a_marked)
    );

    // 加减计数器 Up/down counter
    dual_period_uart_hold_b hold_b (
        .clk(clk),
        .rst_n(rst_rst_out),
        .step(1'd0),
        .up(1'd1),
        .clear(cap_b_late),
        .load(cap_b_valid),
        .din(cap_b_period),
        .mark(1'd0),
        .q(hold_b_q),
        .marked(hold_b_marked)
    );

    // 拆字节发送 Byte sender
    dual_period_uart_send send (
        .clk(clk),
        .rst_n(rst_rst_out),
        .load(rst_tick),
        .word({hold_a_q, hold_b_q}),
        .full(uart_tx_full),
        .data(send_data),
        .we(send_we),
        .busy(send_busy),
        .missed(send_missed)
    );

    // 串口 UART
    dual_period_uart_uart uart (
        .clk(clk),
        .rst_n(rst_rst_out),
        .div(16'd434),
        .rx(1'd1),
        .tx_data(send_data),
        .tx_we(send_we),
        .rx_re(1'd0),
        .tx(uart_tx),
        .tx_full(uart_tx_full),
        .tx_busy(uart_tx_busy),
        .rx_data(uart_rx_data),
        .rx_valid(uart_rx_valid),
        .rx_over(uart_rx_over),
        .rx_bad(uart_rx_bad)
    );

    assign tx = uart_tx;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=500000）
module dual_period_uart_rst (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    output wire         rst_out,  // 给别的块用的复位，低有效 Reset for the other blocks, active low
    output wire         tick  // 节拍 Tick
);
    reg [1:0] go;     // 1 从低位一级一级传上来
    reg [18:0] cnt;
    assign rst_out = go[1];
    assign tick = rst_out && cnt == 19'd499999;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin go <= 2'd0; cnt <= 19'd0; end
        else begin
            go <= {go[0:0], 1'b1};
            if (rst_out) cnt <= tick ? 19'd0 : cnt + 19'd1;
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [2:0] f_free;    // 放开以后过了几拍
    reg [25:0] f_gap;    // 上个节拍以后（或刚放开以后）过了几拍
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
            p_tick: assert (tick == (rst_out && f_gap == 499999) && f_gap <= 499999 && f_gap == cnt && (rst_out || cnt == 0));
            c_free: cover (rst_out);
        end
    end
`endif
endmodule

// 同步与滤波 Synchroniser and glitch filter（ways=2、len_bits=4）
module dual_period_uart_flt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [1:0]   d,  // 外面来的信号 Raw inputs
    input  wire [3:0]   len,  // 滤波长度 Filter length
    output wire [1:0]   q,  // 滤波后的信号 Filtered outputs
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
    assign q = {q1, q0};
    assign settled = (s1[1] == q1) & (s0[1] == q0);
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    wire [1:0] f_s0 = {s1[0], s0[0]}, f_s1 = {s1[1], s0[1]};
    integer k;
    reg [8:0] f_run [0:1];  // 从外面数：同步后的信号和输出连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) for (k = 0; k <= 1; k = k + 1) f_run[k] <= 9'd0;
        else for (k = 0; k <= 1; k = k + 1)
            f_run[k] <= (f_s1[k] != q[k] && !(f_run[k] >= len)) ? f_run[k] + 9'd1 : 9'd0;
    always @(posedge clk) begin
        if (f_ok) begin
            p_sync: assert (f_s0 == $past(d) && f_s1 == $past(f_s0));
            p_short: assert ((q0 == $past(q0) || ($past(f_run[0]) >= $past(len) && $past(f_s1[0]) != $past(q0)))
                && (q1 == $past(q1) || ($past(f_run[1]) >= $past(len) && $past(f_s1[1]) != $past(q1))));
            p_follow: assert ((!($past(f_s1[0]) != $past(q0) && $past(f_run[0]) >= $past(len)) || q0 == $past(f_s1[0]))
                && (!($past(f_s1[1]) != $past(q1) && $past(f_run[1]) >= $past(len)) || q1 == $past(f_s1[1])));
            c_rise: cover (q0 && !$past(q0) && len != 0);
            c_fall: cover (!q0 && $past(q0) && len != 0);
        end
        if (rst_n) begin
            p_settled: assert (settled == (f_s1 == q));
            p_count: assert (f_run[0] == c0 && f_run[1] == c1);
        end
    end
`endif
endmodule

// 捕获与测频 Period capture（bits=24）
module dual_period_uart_cap_a (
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

// 捕获与测频 Period capture（bits=24）
module dual_period_uart_cap_b (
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

// 加减计数器 Up/down counter（bits=24、at_end=wrap）
module dual_period_uart_hold_a (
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
module dual_period_uart_hold_b (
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

// 拆字节发送 Byte sender（bytes=6、head=165）
module dual_period_uart_send (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         load,  // 有新数据 New data
    input  wire [47:0]  word,  // 数据 Data
    input  wire         full,  // 串口缓冲满 UART buffer full
    output wire [7:0]   data,  // 这个字节 Byte
    output wire         we,  // 交给串口 Hand over to the UART
    output wire         busy,  // 这一帧还没交完 Frame not finished
    output wire         missed  // 丢了一个新数据，出一拍 New data dropped, one clock
);
    reg [3:0] left;            // 还要交几个字节；头一个是帧头，最后一个是校验和
    reg [47:0] sh;
    reg [7:0] sum;
    reg missed_r;
    wire head = left == 4'd8, tail = left == 4'd1;
    assign busy = left != 4'd0;
    assign we = busy & ~full;
    assign data = head ? 8'hA5 : tail ? sum : sh[47:40];
    assign missed = missed_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin left <= 4'd0; sh <= 48'd0; sum <= 8'd0; missed_r <= 1'b0; end
        else begin
            missed_r <= load & busy;
            if (!busy) begin
                if (load) begin left <= 4'd8; sh <= word; sum <= 8'd0; end
            end else if (we) begin
                left <= left - 4'd1;
                if (!head && !tail) begin sum <= sum + sh[47:40]; sh <= {sh[39:0], 8'd0}; end
            end
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [47:0] f_word;        // 收下的数据
    reg [3:0] f_sent;          // 从外面数：这一帧交了几个
    reg [7:0] f_sum;           // 从外面加：交出去的数据字节之和
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_word <= 0; f_sent <= 0; f_sum <= 0; end
        else if (load && !busy) begin f_word <= word; f_sent <= 0; f_sum <= 0; end
        else if (we) begin
            f_sent <= f_sent + 1;
            if (f_sent != 0 && f_sent != 7) f_sum <= f_sum + data;
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_wait: assert (!($past(busy) && $past(full)) || (busy && data == $past(data)));
            p_missed: assert (missed == ($past(load) && $past(busy)));
            p_total: assert (!($past(busy) && !busy) || f_sent == 8);
            c_done: cover ($past(busy) && !busy && f_word != 0);
        end
        if (rst_n) begin
            p_quiet: assert (busy || !we);
            p_byte: assert (!busy || ((f_sent != 0 || data == 8'hA5) && (f_sent != 1 || data == f_word[47:40]) && (f_sent != 2 || data == f_word[39:32]) && (f_sent != 3 || data == f_word[31:24]) && (f_sent != 4 || data == f_word[23:16]) && (f_sent != 5 || data == f_word[15:8]) && (f_sent != 6 || data == f_word[7:0]) && (f_sent != 7 || data == sum)));
            p_sum: assert (!busy || sum == f_sum);
            p_keep: assert (!busy || (left + f_sent == 8 && left <= 8 && (f_sent != 0 || sh == ((f_word << 0) & 48'hFFFFFFFFFFFF)) && (f_sent != 2 || sh == ((f_word << 8) & 48'hFFFFFFFFFFFF)) && (f_sent != 3 || sh == ((f_word << 16) & 48'hFFFFFFFFFFFF)) && (f_sent != 4 || sh == ((f_word << 24) & 48'hFFFFFFFFFFFF)) && (f_sent != 5 || sh == ((f_word << 32) & 48'hFFFFFFFFFFFF)) && (f_sent != 6 || sh == ((f_word << 40) & 48'hFFFFFFFFFFFF)) && (f_sent != 7 || sh == ((f_word << 48) & 48'hFFFFFFFFFFFF))
                && (f_sent != 1 || sh == f_word) && (f_sent != 0 || (sh == f_word && sum == 0))));
        end
    end
`endif
endmodule

// 串口 UART（parity=even、stops=1、depth=4、div_bits=16）
module dual_period_uart_uart (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [15:0]  div,  // 一位占几拍 Clocks per bit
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
    wire [15:0] div_1 = (div < 16'd4) ? 16'd4 : div;

    // ---- 发送缓冲
    wire tf_pop;
    wire tf_push = tx_we & ~tx_full;
    wire [7:0] tf_in = tx_data;
    reg [7:0] tf0, tf1, tf2, tf3;
    reg [2:0] tf_n;  // 存了几个
    wire [2:0] tf_after = tf_n - {2'd0, tf_pop};  // 取走以后剩几个
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin tf_n <= 3'd0; tf0 <= 8'd0; tf1 <= 8'd0; tf2 <= 8'd0; tf3 <= 8'd0; end
        else begin
            tf_n <= tf_after + {2'd0, tf_push};
            tf0 <= (tf_push && tf_after == 3'd0) ? tf_in : tf_pop ? tf1 : tf0;
            tf1 <= (tf_push && tf_after == 3'd1) ? tf_in : tf_pop ? tf2 : tf1;
            tf2 <= (tf_push && tf_after == 3'd2) ? tf_in : tf_pop ? tf3 : tf2;
            tf3 <= (tf_push && tf_after == 3'd3) ? tf_in : tf_pop ? 8'd0 : tf3;
        end
    assign tx_full = tf_n == 3'd4;

    // ---- 发送
    reg [10:0] ts;            // 整帧，从低位往外送
    reg [3:0] tn;              // 还剩几位
    reg [15:0] tt, tdiv;
    assign tf_pop = tn == 4'd0 && tf_n != 3'd0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ts <= {11{1'b1}}; tn <= 4'd0; tt <= 16'd1; tdiv <= 16'd4; end
        else if (tf_pop) begin ts <= {1'd1, ^tf0, tf0, 1'b0}; tn <= 4'd11; tt <= div_1; tdiv <= div_1; end
        else if (tn != 4'd0) begin
            if (tt != 16'd1) tt <= tt - 16'd1;
            else begin tt <= tdiv; ts <= {1'b1, ts[10:1]}; tn <= tn - 4'd1; end
        end
    assign tx = ts[0];
    assign tx_busy = tn != 4'd0 || tf_n != 3'd0;

    // ---- 接收
    reg [1:0] sr;              // 两级同步
    reg [8:0] rs;            // 收到的位，先到的在低位
    reg [3:0] rn;              // 还要采几位；0 是在等起始位
    reg [15:0] rt, rdiv;
    reg waiting;               // 起始位还没确认
    reg over_r, bad_r;
    wire take = rn != 4'd0 && rt == 16'd1;
    wire ends = take && !waiting && rn == 4'd1;  // 正在采停止位
    wire fine = sr[1] && ^rs == 1'b0;
    wire rf_push;
    wire rf_pop = rx_re & rx_valid;
    wire [7:0] rf_in = rs[7:0];
    reg [7:0] rf0, rf1, rf2, rf3;
    reg [2:0] rf_n;  // 存了几个
    wire [2:0] rf_after = rf_n - {2'd0, rf_pop};  // 取走以后剩几个
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin rf_n <= 3'd0; rf0 <= 8'd0; rf1 <= 8'd0; rf2 <= 8'd0; rf3 <= 8'd0; end
        else begin
            rf_n <= rf_after + {2'd0, rf_push};
            rf0 <= (rf_push && rf_after == 3'd0) ? rf_in : rf_pop ? rf1 : rf0;
            rf1 <= (rf_push && rf_after == 3'd1) ? rf_in : rf_pop ? rf2 : rf1;
            rf2 <= (rf_push && rf_after == 3'd2) ? rf_in : rf_pop ? rf3 : rf2;
            rf3 <= (rf_push && rf_after == 3'd3) ? rf_in : rf_pop ? 8'd0 : rf3;
        end
    assign rx_valid = rf_n != 3'd0;
    assign rx_data = rf0;
    wire room = rf_after != 3'd4;
    assign rf_push = ends && fine && room;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            sr <= 2'b11; rs <= 9'd0; rn <= 4'd0; rt <= 16'd1; rdiv <= 16'd4; waiting <= 1'b0; over_r <= 1'b0; bad_r <= 1'b0;
        end else begin
            sr <= {sr[0], rx};
            over_r <= ends && fine && !room;
            bad_r <= ends && !fine;
            if (rn == 4'd0) begin
                if (!sr[1]) begin rn <= 4'd10; waiting <= 1'b1; rdiv <= div_1; rt <= div_1 >> 1; end
            end else if (!take) rt <= rt - 16'd1;
            else begin
                rt <= rdiv;
                if (waiting) begin waiting <= 1'b0; if (sr[1]) rn <= 4'd0; end  // 半位以后又高了：是干扰，不算
                else begin rn <= rn - 4'd1; if (rn != 4'd1) rs <= {sr[1], rs[8:1]}; end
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
    reg [10:0] f_frame;       // 这一帧该发的位
    reg [16:0] f_age, f_rage;  // 这一位发了几拍；离上次采样（或刚开始）几拍
    reg [8:0] f_seen;        // 从外面收：第几次采到的放第几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_frame <= 0; f_age <= 0; f_rage <= 0; f_seen <= 0; end
        else begin
            if (tf_pop) begin f_frame <= {1'd1, ^tf0, tf0, 1'b0}; f_age <= 0; end
            else if (tn != 0) f_age <= tt == 1 ? 0 : f_age + 1;
            f_rage <= (rn == 0 || take) ? 0 : f_rage + 1;
            if (take && waiting) f_seen <= 0;
            else if (take && rn != 1) f_seen[10 - rn] <= sr[1];
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_bit: assert (tn == 0 || tn == $past(tn) || $past(tn) == 0 || $past(f_age) + 1 == tdiv);
            p_tx_fifo: assert ((tf0 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 0) ? $past(tf_in) : $past(tf_pop) ? $past(tf1) : $past(tf0)))
                && (tf1 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 1) ? $past(tf_in) : $past(tf_pop) ? $past(tf2) : $past(tf1)))
                && (tf2 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 2) ? $past(tf_in) : $past(tf_pop) ? $past(tf3) : $past(tf2)))
                && (tf3 == (($past(tf_push) && $past(tf_n) - $past(tf_pop) == 3) ? $past(tf_in) : $past(tf_pop) ? 8'd0 : $past(tf3)))
                && tf_n == $past(tf_n) + $past(tf_push) - $past(tf_pop));
            p_rx_fifo: assert ((rf0 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 0) ? $past(rf_in) : $past(rf_pop) ? $past(rf1) : $past(rf0)))
                && (rf1 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 1) ? $past(rf_in) : $past(rf_pop) ? $past(rf2) : $past(rf1)))
                && (rf2 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 2) ? $past(rf_in) : $past(rf_pop) ? $past(rf3) : $past(rf2)))
                && (rf3 == (($past(rf_push) && $past(rf_n) - $past(rf_pop) == 3) ? $past(rf_in) : $past(rf_pop) ? 8'd0 : $past(rf3)))
                && rf_n == $past(rf_n) + $past(rf_push) - $past(rf_pop));
            p_over: assert (rx_over == ($past(ends) && $past(fine) && $past(rf_n) == 4 && !$past(rx_re)));
            p_byte: assert (!$past(rf_push) || ($past(rf_in) == $past(f_seen[7:0]) && $past(sr[1]) && ^$past(f_seen) == 1'b0));
            c_sent: cover (!tx_busy && $past(tx_busy) && f_frame[1]);
            c_got: cover (rx_valid && rx_data == 8'hFF);
        end
        if (rst_n) begin
            p_rest: assert (tn != 0 || tx);
            p_line: assert (tn == 0 || (tn <= 11 && ts == ((f_frame >> (11 - tn)) | ~({11{1'b1}} >> (11 - tn)))));
            p_sample: assert (!take || f_rage + 1 == (waiting ? (rdiv >> 1) : rdiv));
            p_state: assert (tdiv >= 4 && rdiv >= 4 && tt != 0 && rt != 0 && tf_n <= 4 && rf_n <= 4
                && (tn == 0 || (f_age + tt == tdiv && f_age < tdiv)) && (tn != 0 || &ts)
                && (rn == 0 || (f_rage + rt == (waiting ? (rdiv >> 1) : rdiv) && f_rage < rdiv))
                && rn <= 10 && (!waiting || rn == 10) && (rn == 0 || waiting || (rs >> (rn - 1)) == f_seen));
        end
    end
`ifdef GUIDE
    reg [7:0] f_t = 0;
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin assume (rst_n == f_past); assume (div == 4); assume (!rx_re); assume (tx_data == 8'h55); assume (tx_we == (f_t == 3));
        assume (rx == !(f_t >= 4 && f_t < 8 || f_t >= 40 && f_t < 44)); end
`endif
`endif
endmodule

`default_nettype wire
