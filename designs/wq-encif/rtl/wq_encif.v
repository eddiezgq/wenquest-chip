// WQ-ENCIF 编码器接口芯片 WQ-ENCIF incremental encoder interface  A
// 示例设计，未流片，未经硅验证 Example design: not taped out, not proven in silicon
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module wq_encif (
    input  wire clk,  // 时钟 50 MHz 50 MHz clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire enc_a,  // 编码器 A 相 Encoder A
    input  wire enc_b,  // 编码器 B 相 Encoder B
    input  wire enc_z,  // 编码器 Z 相（每转一个） Encoder index, once per turn
    input  wire sclk,  // SPI 时钟，不超过 5 MHz SPI clock, up to 5 MHz
    input  wire cs_n,  // SPI 片选，低有效 SPI chip select, active low
    input  wire mosi,  // SPI 主机发、芯片收 SPI data in
    output wire miso  // SPI 芯片发、主机收 SPI data out
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire [2:0] flt_q;
    wire flt_settled;
    wire quad_step;
    wire quad_up;
    wire quad_lost;
    wire quad_index;
    wire quad_clear;
    wire quad_dir;
    wire [31:0] cnt_q;
    wire [31:0] cnt_marked;
    wire spi_miso;
    wire [6:0] spi_raddr;
    wire spi_we;
    wire [6:0] spi_waddr;
    wire [31:0] spi_wdata;
    wire [31:0] regs_rdata;
    wire regs_ctrl_en;
    wire regs_ctrl_inv;
    wire regs_ctrl_zclr;
    wire [3:0] regs_ctrl_flen;
    wire regs_status_err_q;
    wire regs_status_ivld_q;
    wire regs_count_now_we;
    wire [31:0] regs_count_now_wd;

    // 同步与滤波 Synchroniser and glitch filter
    wq_encif_flt flt (
        .clk(clk),
        .rst_n(rst_in),
        .d({enc_z, enc_b, enc_a}),
        .len(regs_ctrl_flen),
        .q(flt_q),
        .settled(flt_settled)
    );

    // 正交解码 Quadrature decoder
    wq_encif_quad quad (
        .clk(clk),
        .rst_n(rst_in),
        .a(flt_q[0]),
        .b(flt_q[1]),
        .z(flt_q[2]),
        .settled(flt_settled),
        .en(regs_ctrl_en),
        .inv(regs_ctrl_inv),
        .clear_on_index(regs_ctrl_zclr),
        .step(quad_step),
        .up(quad_up),
        .lost(quad_lost),
        .index(quad_index),
        .clear(quad_clear),
        .dir(quad_dir)
    );

    // 加减计数器 Up/down counter
    wq_encif_cnt cnt (
        .clk(clk),
        .rst_n(rst_in),
        .step(quad_step),
        .up(quad_up),
        .clear(quad_clear),
        .load(regs_count_now_we),
        .din(regs_count_now_wd),
        .mark(quad_index),
        .q(cnt_q),
        .marked(cnt_marked)
    );

    // SPI 从机 SPI slave
    wq_encif_spi spi (
        .clk(clk),
        .rst_n(rst_in),
        .sclk(sclk),
        .cs_n(cs_n),
        .mosi(mosi),
        .rdata(regs_rdata),
        .miso(spi_miso),
        .raddr(spi_raddr),
        .we(spi_we),
        .waddr(spi_waddr),
        .wdata(spi_wdata)
    );

    // 寄存器表 Register table
    wq_encif_regs regs (
        .clk(clk),
        .rst_n(rst_in),
        .raddr(spi_raddr),
        .we(spi_we),
        .waddr(spi_waddr),
        .wdata(spi_wdata),
        .status_dir(quad_dir),
        .status_err(quad_lost),
        .status_ivld(quad_index),
        .status_fa(flt_q[0]),
        .status_fb(flt_q[1]),
        .status_fz(flt_q[2]),
        .count_now(cnt_q),
        .index_at(cnt_marked),
        .rdata(regs_rdata),
        .ctrl_en(regs_ctrl_en),
        .ctrl_inv(regs_ctrl_inv),
        .ctrl_zclr(regs_ctrl_zclr),
        .ctrl_flen(regs_ctrl_flen),
        .status_err_q(regs_status_err_q),
        .status_ivld_q(regs_status_ivld_q),
        .count_now_we(regs_count_now_we),
        .count_now_wd(regs_count_now_wd)
    );

    assign miso = spi_miso;
endmodule

// 同步与滤波 Synchroniser and glitch filter（ways=3、len_bits=4）
module wq_encif_flt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [2:0]   d,  // 外面来的信号 Raw inputs
    input  wire [3:0]   len,  // 滤波长度 Filter length
    output wire [2:0]   q,  // 滤波后的信号 Filtered outputs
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
    assign q = {q2, q1, q0};
    assign settled = (s2[1] == q2) & (s1[1] == q1) & (s0[1] == q0);
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    wire [2:0] f_s0 = {s2[0], s1[0], s0[0]}, f_s1 = {s2[1], s1[1], s0[1]};
    integer k;
    reg [8:0] f_run [0:2];  // 从外面数：同步后的信号和输出连续几拍不同
    always @(posedge clk or negedge rst_n)
        if (!rst_n) for (k = 0; k <= 2; k = k + 1) f_run[k] <= 9'd0;
        else for (k = 0; k <= 2; k = k + 1)
            f_run[k] <= (f_s1[k] != q[k] && !(f_run[k] >= len)) ? f_run[k] + 9'd1 : 9'd0;
    always @(posedge clk) begin
        if (f_ok) begin
            p_sync: assert (f_s0 == $past(d) && f_s1 == $past(f_s0));
            p_short: assert ((q0 == $past(q0) || ($past(f_run[0]) >= $past(len) && $past(f_s1[0]) != $past(q0)))
                && (q1 == $past(q1) || ($past(f_run[1]) >= $past(len) && $past(f_s1[1]) != $past(q1)))
                && (q2 == $past(q2) || ($past(f_run[2]) >= $past(len) && $past(f_s1[2]) != $past(q2))));
            p_follow: assert ((!($past(f_s1[0]) != $past(q0) && $past(f_run[0]) >= $past(len)) || q0 == $past(f_s1[0]))
                && (!($past(f_s1[1]) != $past(q1) && $past(f_run[1]) >= $past(len)) || q1 == $past(f_s1[1]))
                && (!($past(f_s1[2]) != $past(q2) && $past(f_run[2]) >= $past(len)) || q2 == $past(f_s1[2])));
            c_rise: cover (q0 && !$past(q0) && len != 0);
            c_fall: cover (!q0 && $past(q0) && len != 0);
        end
        if (rst_n) begin
            p_settled: assert (settled == (f_s1 == q));
            p_count: assert (f_run[0] == c0 && f_run[1] == c1 && f_run[2] == c2);
        end
    end
`endif
endmodule

// 正交解码 Quadrature decoder（times=4）
module wq_encif_quad (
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

// 加减计数器 Up/down counter（bits=32、at_end=wrap）
module wq_encif_cnt (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         step,  // 走一步 One step
    input  wire         up,  // 1 加，0 减 1 = up, 0 = down
    input  wire         clear,  // 清零 Clear
    input  wire         load,  // 置数 Load
    input  wire [31:0]  din,  // 置成多少 Value to load
    input  wire         mark,  // 锁存这一刻的计数 Latch the count now
    output wire [31:0]  q,  // 计数 Count
    output wire [31:0]  marked  // 锁存下来的计数 Latched count
);
    reg [31:0] q_r, mark_r;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q_r <= 32'd0; mark_r <= 32'd0; end
        else begin
            if (load) q_r <= din;
            else if (clear) q_r <= 32'd0;
            else if (step) q_r <= q_r + (up ? 32'd1 : {32{1'b1}});  // 一个加法器加 ±1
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
                    if ($past(step) && $past(q) == ($past(up) ? {32{1'b1}} : 32'd0)) p_end: assert (q == ($past(up) ? 32'd0 : {32{1'b1}}));
                    else if ($past(step)) p_step: assert ($past(up) ? q == $past(q) + 32'd1 : q == $past(q) - 32'd1);
                end
            end
            p_mark: assert (marked == ($past(mark) ? $past(q) : $past(marked)));
            c_top: cover (&q && !$past(load) && $past(step));
            c_zero: cover (q == 0 && !$past(load) && !$past(clear) && $past(step));
        end
    end
`endif
endmodule

// SPI 从机 SPI slave（mode=0、data_bits=32）
module wq_encif_spi (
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

// 寄存器表 Register table（data_bits=32）
module wq_encif_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [31:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [31:0]  wdata,  // 写什么 What to write
    output wire         ctrl_en,  // 计数使能 Count enable
    output wire         ctrl_inv,  // 方向取反 Invert direction
    output wire         ctrl_zclr,  // Z 相上升沿清零计数 Clear count on index
    output wire [3:0]   ctrl_flen,  // 滤波长度 N：输入连续 N+1 拍不同才认 Filter length N: a change must hold for N+1 clocks
    input  wire         status_dir,  // 最近方向，1 是正转 Last direction, 1 = forward
    input  wire         status_err,  // 丢步：A、B 同时跳变，写 1 清除（事件） Missed step: A and B changed together, write 1 to clear (event)
    output wire         status_err_q,  // 丢步：A、B 同时跳变，写 1 清除 Missed step: A and B changed together, write 1 to clear
    input  wire         status_ivld,  // 已锁存 Z 位置，写 1 清除（事件） Index latched, write 1 to clear (event)
    output wire         status_ivld_q,  // 已锁存 Z 位置，写 1 清除 Index latched, write 1 to clear
    input  wire         status_fa,  // 滤波后的 A Filtered A
    input  wire         status_fb,  // 滤波后的 B Filtered B
    input  wire         status_fz,  // 滤波后的 Z Filtered Z
    input  wire [31:0]  count_now,  // 32 位有符号计数，写入就是置数 Signed 32-bit count, writing sets it
    output wire         count_now_we,  // 32 位有符号计数，写入就是置数（装入脉冲） Signed 32-bit count, writing sets it (load pulse)
    output wire [31:0]  count_now_wd,  // 32 位有符号计数，写入就是置数（装入数据） Signed 32-bit count, writing sets it (load data)
    input  wire [31:0]  index_at  // Z 相上升沿那一拍的计数 Count at the index edge
);
    reg ctrl_en_r;
    reg ctrl_inv_r;
    reg ctrl_zclr_r;
    reg [3:0] ctrl_flen_r;
    reg status_err_r;
    reg status_ivld_r;
    reg [31:0] rd;
    always @* case (raddr)
        7'h00: rd = {32'h454E4331};
        7'h01: rd = {24'd0, ctrl_flen_r, 1'd0, ctrl_zclr_r, ctrl_inv_r, ctrl_en_r};
        7'h02: rd = {26'd0, status_fz, status_fb, status_fa, status_ivld_r, status_err_r, status_dir};
        7'h03: rd = {count_now};
        7'h04: rd = {index_at};
        default: rd = 32'd0;
    endcase
    assign rdata = rd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            ctrl_en_r <= 1'h1;
            ctrl_inv_r <= 1'h0;
            ctrl_zclr_r <= 1'h0;
            ctrl_flen_r <= 4'h3;
            status_err_r <= 1'h0;
            status_ivld_r <= 1'h0;
        end else begin
            if (we && waddr == 7'h01) ctrl_en_r <= wdata[0];
            if (we && waddr == 7'h01) ctrl_inv_r <= wdata[1];
            if (we && waddr == 7'h01) ctrl_zclr_r <= wdata[2];
            if (we && waddr == 7'h01) ctrl_flen_r <= wdata[7:4];
            status_err_r <= (status_err_r | status_err) & ~((we && waddr == 7'h02) ? wdata[1] : 1'd0);
            status_ivld_r <= (status_ivld_r | status_ivld) & ~((we && waddr == 7'h02) ? wdata[2] : 1'd0);
        end
    assign ctrl_en = ctrl_en_r;
    assign ctrl_inv = ctrl_inv_r;
    assign ctrl_zclr = ctrl_zclr_r;
    assign ctrl_flen = ctrl_flen_r;
    assign status_err_q = status_err_r;
    assign status_ivld_q = status_ivld_r;
    assign count_now_we = we && waddr == 7'h03;
    assign count_now_wd = wdata[31:0];
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_ctrl_en: assert (ctrl_en == ($past(we && waddr == 7'd1) ? $past(wdata[0]) : $past(ctrl_en)));
            c_ctrl_en: cover (ctrl_en != $past(ctrl_en));
            p_ctrl_inv: assert (ctrl_inv == ($past(we && waddr == 7'd1) ? $past(wdata[1]) : $past(ctrl_inv)));
            c_ctrl_inv: cover (ctrl_inv != $past(ctrl_inv));
            p_ctrl_zclr: assert (ctrl_zclr == ($past(we && waddr == 7'd1) ? $past(wdata[2]) : $past(ctrl_zclr)));
            c_ctrl_zclr: cover (ctrl_zclr != $past(ctrl_zclr));
            p_ctrl_flen: assert (ctrl_flen == ($past(we && waddr == 7'd1) ? $past(wdata[7:4]) : $past(ctrl_flen)));
            c_ctrl_flen: cover (ctrl_flen != $past(ctrl_flen));
            p_status_err: assert (status_err_q == (($past(status_err_q) | $past(status_err)) & ~($past(we && waddr == 7'd2) ? $past(wdata[1]) : 1'd0)));
            p_status_ivld: assert (status_ivld_q == (($past(status_ivld_q) | $past(status_ivld)) & ~($past(we && waddr == 7'd2) ? $past(wdata[2]) : 1'd0)));
        end
        if (rst_n) begin
            p_count_now: assert (count_now_we == (we && waddr == 7'd3) && count_now_wd == wdata[31:0]);
            p_read: assert ((raddr != 7'd0 || rdata == {32'h454E4331}) && (raddr != 7'd1 || rdata == {24'd0, ctrl_flen, 1'd0, ctrl_zclr, ctrl_inv, ctrl_en}) && (raddr != 7'd2 || rdata == {26'd0, status_fz, status_fb, status_fa, status_ivld_q, status_err_q, status_dir}) && (raddr != 7'd3 || rdata == {count_now}) && (raddr != 7'd4 || rdata == {index_at}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || raddr == 7'd2 || raddr == 7'd3 || raddr == 7'd4 || rdata == 32'd0);
        end
    end
`endif
endmodule

`default_nettype wire
