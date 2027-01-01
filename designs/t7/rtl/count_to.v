// count_to count_to  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module count_to (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire sclk,  // SPI 时钟 sclk
    input  wire cs_n,  // 片选，低有效 cs_n
    input  wire mosi,  // 数据进 mosi
    output wire miso,  // 数据出 miso
    input  wire a,  // A 相 a
    input  wire b,  // B 相 b
    output wire irq  // 到数中断 irq
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire bus_miso;
    wire [6:0] bus_raddr;
    wire bus_we;
    wire [6:0] bus_waddr;
    wire [31:0] bus_wdata;
    wire [1:0] flt_q;
    wire flt_settled;
    wire dec_step;
    wire dec_up;
    wire dec_lost;
    wire dec_index;
    wire dec_clear;
    wire dec_dir;
    wire [15:0] cnt_q;
    wire [15:0] cnt_marked;
    wire cmp_hit;
    wire cmp_same;
    wire cmp_above;
    wire [31:0] regs_rdata;
    wire regs_count_v_we;
    wire [15:0] regs_count_v_wd;
    wire regs_irq_at_q;

    // 复位与时钟节拍 Reset and clock tick
    count_to_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SPI 从机 SPI slave
    count_to_bus bus (
        .clk(clk),
        .rst_n(rst_rst_out),
        .sclk(sclk),
        .cs_n(cs_n),
        .mosi(mosi),
        .rdata(regs_rdata),
        .miso(bus_miso),
        .raddr(bus_raddr),
        .we(bus_we),
        .waddr(bus_waddr),
        .wdata(bus_wdata)
    );

    // 同步与滤波 Synchroniser and glitch filter
    count_to_flt flt (
        .clk(clk),
        .rst_n(rst_rst_out),
        .d({b, a}),
        .len(4'd5),
        .q(flt_q),
        .settled(flt_settled)
    );

    // 正交解码 Quadrature decoder
    count_to_dec dec (
        .clk(clk),
        .rst_n(rst_rst_out),
        .a(flt_q[0]),
        .b(flt_q[1]),
        .z(1'd0),
        .settled(flt_settled),
        .en(1'd1),
        .inv(1'd0),
        .clear_on_index(1'd0),
        .step(dec_step),
        .up(dec_up),
        .lost(dec_lost),
        .index(dec_index),
        .clear(dec_clear),
        .dir(dec_dir)
    );

    // 加减计数器 Up/down counter
    count_to_cnt cnt (
        .clk(clk),
        .rst_n(rst_rst_out),
        .step(dec_step),
        .up(dec_up),
        .clear(1'd0),
        .load(regs_count_v_we),
        .din(regs_count_v_wd),
        .mark(1'd0),
        .q(cnt_q),
        .marked(cnt_marked)
    );

    // 到值比较 Compare with a set value
    count_to_cmp cmp (
        .clk(clk),
        .rst_n(rst_rst_out),
        .en(1'd1),
        .value(cnt_q),
        .at(16'd50000),
        .hit(cmp_hit),
        .same(cmp_same),
        .above(cmp_above)
    );

    // 寄存器表 Register table
    count_to_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(bus_raddr),
        .we(bus_we),
        .waddr(bus_waddr),
        .wdata(bus_wdata),
        .count_v(cnt_q),
        .irq_at(cmp_hit),
        .rdata(regs_rdata),
        .count_v_we(regs_count_v_we),
        .count_v_wd(regs_count_v_wd),
        .irq_at_q(regs_irq_at_q)
    );

    assign miso = bus_miso;
    assign irq = regs_irq_at_q;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module count_to_rst (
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

// SPI 从机 SPI slave（mode=0、data_bits=32）
module count_to_bus (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         sclk,  // SPI 时钟 SPI clock
    input  wire         cs_n,  // 片选，低有效 Chip select, active low
    input  wire         mosi,  // 主机发来的数据 Data from the master
    output wire         miso,  // 发给主机的数据 Data to the master
    output wire [6:0]   raddr,  // 要读的寄存器 Register to read
    input  wire [31:0]  rdata,  // 那个寄存器的值 Its value
    output wire         we,  // 写寄存器 Write a register
    output wire [6:0]   waddr,  // 写哪个 Which one
    output wire [31:0]  wdata  // 写什么 What to write
);
    reg [1:0] ssck, scs, smo;  // 两级同步
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ssck <= 2'b00; scs <= 2'b11; smo <= 2'b00; end
        else begin ssck <= {ssck[0], sclk}; scs <= {scs[0], cs_n}; smo <= {smo[0], mosi}; end
    wire rise = ~ssck[1] & ssck[0], fall = ssck[1] & ~ssck[0];
    wire take = rise, give = fall;  // 模式 0：在哪个沿收、哪个沿换下一位
    wire sel = ~scs[1];
    reg [5:0] bits;            // 已收到几位
    reg [7:0] cmd;
    reg [31:0] sh;           // 读：往外移；写：往里移
    wire [7:0] cmd_n = {cmd[6:0], smo[1]};
    assign raddr = cmd_n[6:0];
    assign we = sel & take & (bits == 6'd39) & cmd[7];
    assign waddr = cmd[6:0];
    assign wdata = {sh[30:0], smo[1]};
    assign miso = sel & (bits >= 6'd8) & ~cmd[7] & sh[31];
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin bits <= 6'd0; cmd <= 8'd0; sh <= 32'd0; end
        else if (!sel) begin bits <= 6'd0; cmd <= 8'd0; sh <= 32'd0; end
        else begin
            if (take && bits < 6'd40) begin
                bits <= bits + 6'd1;
                if (bits < 6'd8) begin
                    cmd <= cmd_n;
                    if (bits == 6'd7) sh <= cmd_n[7] ? 32'd0 : rdata;
                end else if (cmd[7]) sh <= wdata;
            end
            if (give && !cmd[7] && bits > 6'd8 && bits < 6'd40) sh <= {sh[30:0], 1'b0};
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg f_wrote;               // 这一帧写过了
    reg [31:0] f_word;       // 命令收完那一拍的 rdata
    reg [5:0] f_moved;         // 已经往外移了几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else if (!sel) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else begin
            if (we) f_wrote <= 1'b1;
            if (take && bits == 6'd7) f_word <= rdata;
            if (give && bits > 6'd8 && bits < 6'd40) f_moved <= f_moved + 6'd1;
        end
    // 到这时候该移了几位：收了一位、还没换下一位时少一
    wire [5:0] f_due = bits == 6'd8 ? 6'd0 : (bits == 6'd40 || ssck[1] == 1'b1) ? bits - 6'd9 : bits - 6'd8;
    always @(posedge clk) begin
        if (f_ok) begin
            p_idle: assert ($past(sel) || (bits == 0 && cmd == 0));
            p_command: assert (!($past(sel) && $past(bits) >= 8) || cmd == $past(cmd));
            c_write: cover (we);
            c_read: cover (bits == 6'd40 && !cmd[7]);
        end
        if (rst_n) begin
            p_quiet: assert (sel || (!we && !miso));
            p_bits: assert (bits <= 6'd40 && (bits >= 8 || (cmd >> bits) == 0));
            p_when: assert (!we || (cmd[7] && bits == 6'd39));
            p_once: assert (!f_wrote || (!we && bits == 6'd40));
            p_snapshot: assert (!(bits >= 8 && !cmd[7]) || miso == (sel && f_word[(32 - 1 - f_moved) & 31]));
            p_shift: assert ((!(bits >= 8 && !cmd[7]) || (sh == (f_word << f_moved) && f_moved == f_due))
                && (bits >= 8 || f_moved == 0));
        end
    end
`ifdef GUIDE
    reg [1:0] f_beat = 2'd0;
    always @(posedge clk) f_beat <= f_beat + 2'd1;
    (* anyconst *) reg f_write;
    always @* begin assume (rst_n == f_past); assume (!cs_n); assume (sclk == f_beat[1]); assume (mosi == f_write); end
`endif
`endif
endmodule

// 同步与滤波 Synchroniser and glitch filter（ways=2、len_bits=4）
module count_to_flt (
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

// 正交解码 Quadrature decoder（times=4）
module count_to_dec (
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

// 加减计数器 Up/down counter（bits=16、at_end=wrap）
module count_to_cnt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         step,  // 走一步 One step
    input  wire         up,  // 1 加，0 减 1 = up, 0 = down
    input  wire         clear,  // 清零 Clear
    input  wire         load,  // 置数 Load
    input  wire [15:0]  din,  // 置成多少 Value to load
    input  wire         mark,  // 锁存这一刻的计数 Latch the count now
    output wire [15:0]  q,  // 计数 Count
    output wire [15:0]  marked  // 锁存下来的计数 Latched count
);
    reg [15:0] q_r, mark_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q_r <= 16'd0; mark_r <= 16'd0; end
        else begin
            if (load) q_r <= din;
            else if (clear) q_r <= 16'd0;
            else if (step) q_r <= q_r + (up ? 16'd1 : {16{1'b1}});  // 一个加法器加 ±1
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
                    if ($past(step) && $past(q) == ($past(up) ? {16{1'b1}} : 16'd0)) p_end: assert (q == ($past(up) ? 16'd0 : {16{1'b1}}));
                    else if ($past(step)) p_step: assert ($past(up) ? q == $past(q) + 16'd1 : q == $past(q) - 16'd1);
                end
            end
            p_mark: assert (marked == ($past(mark) ? $past(q) : $past(marked)));
            c_top: cover (&q && !$past(load) && $past(step));
            c_zero: cover (q == 0 && !$past(load) && !$past(clear) && $past(step));
        end
    end
`endif
endmodule

// 到值比较 Compare with a set value（bits=16）
module count_to_cmp (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         en,  // 使能 Enable
    input  wire [15:0]  value,  // 盯着的数 Number to watch
    input  wire [15:0]  at,  // 设定值 Set value
    output wire         hit,  // 刚到设定值，出一拍 Just reached, one clock
    output wire         same,  // 正好相等 Equal
    output wire         above  // 超过设定值 Above the set value
);
    reg hit_r, same_r, above_r;
    wire now = en & (value == at);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin hit_r <= 1'b0; same_r <= 1'b0; above_r <= 1'b0; end
        else begin
            hit_r <= now & ~same_r;
            same_r <= now;
            above_r <= en & (value > at);
        end
    assign hit = hit_r;
    assign same = same_r;
    assign above = above_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg f_hit;  // 出过一次 hit，而且已经离开
    always @(posedge clk or negedge rst_n)
        if (!rst_n) f_hit <= 1'b0;
        else if (hit) f_hit <= 1'b1;
    always @(posedge clk) begin
        if (f_ok) begin
            p_same: assert (same == ($past(en) && $past(value) == $past(at)));
            p_above: assert (above == ($past(en) && $past(value) > $past(at)));
            p_every: assert (!(same && !$past(same)) || hit);
            p_true: assert (!hit || (same && !$past(same)));
            p_once: assert (!(hit && $past(hit)));
            p_off: assert ($past(en) || !(hit || same || above));
            c_hit: cover (hit);
            c_again: cover (hit && f_hit);
            c_above: cover (above);
        end
    end
`endif
endmodule

// 寄存器表 Register table（data_bits=32）
module count_to_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [31:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [31:0]  wdata,  // 写什么 What to write
    input  wire [15:0]  count_v,  // v v
    output wire         count_v_we,  // v（装入脉冲） v (load pulse)
    output wire [15:0]  count_v_wd,  // v（装入数据） v (load data)
    input  wire         irq_at,  // at（事件） at (event)
    output wire         irq_at_q  // at at
);
    reg irq_at_r;
    reg [31:0] rd;
    always @* case (raddr)
        7'h00: rd = {16'd0, count_v};
        7'h01: rd = {31'd0, irq_at_r};
        default: rd = 32'd0;
    endcase
    assign rdata = rd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            irq_at_r <= 1'h0;
        end else begin
            irq_at_r <= (irq_at_r & ~((we && waddr == 7'h01) ? wdata[0] : 1'd0)) | irq_at;
        end
    assign count_v_we = we && waddr == 7'h00;
    assign count_v_wd = wdata[15:0];
    assign irq_at_q = irq_at_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_irq_at: assert (irq_at_q == (($past(irq_at_q) & ~($past(we && waddr == 7'd1) ? $past(wdata[0]) : 1'd0)) | $past(irq_at)));
        end
        if (rst_n) begin
            p_count_v: assert (count_v_we == (we && waddr == 7'd0) && count_v_wd == wdata[15:0]);
            p_read: assert ((raddr != 7'd0 || rdata == {16'd0, count_v}) && (raddr != 7'd1 || rdata == {31'd0, irq_at_q}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || rdata == 32'd0);
        end
    end
`endif
endmodule

`default_nettype wire
