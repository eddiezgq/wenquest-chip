// 单相半桥 PWM 芯片 Single half-bridge PWM  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module half_bridge_pwm (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire sclk,  // SPI 时钟 SPI clock
    input  wire cs_n,  // SPI 片选，低有效 SPI chip select, active low
    input  wire mosi,  // SPI 主机发、芯片收 SPI data in
    output wire miso,  // SPI 芯片发、主机收 SPI data out
    input  wire fault,  // 故障输入，高有效 Fault input, active high
    output wire pwm_hi,  // 上管驱动，高为开 High-side gate, high = on
    output wire pwm_lo  // 下管驱动，高为开 Low-side gate, high = on
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire spi_miso;
    wire [6:0] spi_raddr;
    wire spi_we;
    wire [6:0] spi_waddr;
    wire [15:0] spi_wdata;
    wire [15:0] regs_rdata;
    wire regs_ctrl_en;
    wire regs_ctrl_clear;
    wire [7:0] regs_top_val;
    wire [7:0] regs_duty_val;
    wire [7:0] regs_dead_val;
    wire gen_hi;
    wire gen_lo;
    wire gen_start;
    wire [1:0] lock_q;
    wire lock_tripped;
    wire lock_which;

    // 复位与时钟节拍 Reset and clock tick
    half_bridge_pwm_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SPI 从机 SPI slave
    half_bridge_pwm_spi spi (
        .clk(clk),
        .rst_n(rst_rst_out),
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
    half_bridge_pwm_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(spi_raddr),
        .we(spi_we),
        .waddr(spi_waddr),
        .wdata(spi_wdata),
        .status_tripped(lock_tripped),
        .rdata(regs_rdata),
        .ctrl_en(regs_ctrl_en),
        .ctrl_clear(regs_ctrl_clear),
        .top_val(regs_top_val),
        .duty_val(regs_duty_val),
        .dead_val(regs_dead_val)
    );

    // 中心对齐 PWM Centre-aligned PWM
    half_bridge_pwm_gen gen (
        .clk(clk),
        .rst_n(rst_rst_out),
        .en(regs_ctrl_en),
        .kill(lock_tripped),
        .top(regs_top_val),
        .dead(regs_dead_val),
        .duty(regs_duty_val),
        .hi(gen_hi),
        .lo(gen_lo),
        .start(gen_start)
    );

    // 故障封锁 Fault lockout
    half_bridge_pwm_lock lock (
        .clk(clk),
        .rst_n(rst_rst_out),
        .fault(fault),
        .len(4'd5),
        .clear(regs_ctrl_clear),
        .d({gen_lo, gen_hi}),
        .q(lock_q),
        .tripped(lock_tripped),
        .which(lock_which)
    );

    assign miso = spi_miso;
    assign pwm_hi = lock_q[0];
    assign pwm_lo = lock_q[1];
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module half_bridge_pwm_rst (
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

// SPI 从机 SPI slave（mode=3、data_bits=16）
module half_bridge_pwm_spi (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         sclk,  // SPI 时钟 SPI clock
    input  wire         cs_n,  // 片选，低有效 Chip select, active low
    input  wire         mosi,  // 主机发来的数据 Data from the master
    output wire         miso,  // 发给主机的数据 Data to the master
    output wire [6:0]   raddr,  // 要读的寄存器 Register to read
    input  wire [15:0]  rdata,  // 那个寄存器的值 Its value
    output wire         we,  // 写寄存器 Write a register
    output wire [6:0]   waddr,  // 写哪个 Which one
    output wire [15:0]  wdata  // 写什么 What to write
);
    reg [1:0] ssck, scs, smo;  // 两级同步
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin ssck <= 2'b11; scs <= 2'b11; smo <= 2'b00; end
        else begin ssck <= {ssck[0], sclk}; scs <= {scs[0], cs_n}; smo <= {smo[0], mosi}; end
    wire rise = ~ssck[1] & ssck[0], fall = ssck[1] & ~ssck[0];
    wire take = rise, give = fall;  // 模式 3：在哪个沿收、哪个沿换下一位
    wire sel = ~scs[1];
    reg [5:0] bits;            // 已收到几位
    reg [7:0] cmd;
    reg [15:0] sh;           // 读：往外移；写：往里移
    wire [7:0] cmd_n = {cmd[6:0], smo[1]};
    assign raddr = cmd_n[6:0];
    assign we = sel & take & (bits == 6'd23) & cmd[7];
    assign waddr = cmd[6:0];
    assign wdata = {sh[14:0], smo[1]};
    assign miso = sel & (bits >= 6'd8) & ~cmd[7] & sh[15];
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin bits <= 6'd0; cmd <= 8'd0; sh <= 16'd0; end
        else if (!sel) begin bits <= 6'd0; cmd <= 8'd0; sh <= 16'd0; end
        else begin
            if (take && bits < 6'd24) begin
                bits <= bits + 6'd1;
                if (bits < 6'd8) begin
                    cmd <= cmd_n;
                    if (bits == 6'd7) sh <= cmd_n[7] ? 16'd0 : rdata;
                end else if (cmd[7]) sh <= wdata;
            end
            if (give && !cmd[7] && bits > 6'd8 && bits < 6'd24) sh <= {sh[14:0], 1'b0};
        end
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg f_wrote;               // 这一帧写过了
    reg [15:0] f_word;       // 命令收完那一拍的 rdata
    reg [5:0] f_moved;         // 已经往外移了几位
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else if (!sel) begin f_wrote <= 1'b0; f_word <= 0; f_moved <= 0; end
        else begin
            if (we) f_wrote <= 1'b1;
            if (take && bits == 6'd7) f_word <= rdata;
            if (give && bits > 6'd8 && bits < 6'd24) f_moved <= f_moved + 6'd1;
        end
    // 到这时候该移了几位：收了一位、还没换下一位时少一
    wire [5:0] f_due = bits == 6'd8 ? 6'd0 : (bits == 6'd24 || ssck[1] == 1'b1) ? bits - 6'd9 : bits - 6'd8;
    always @(posedge clk) begin
        if (f_ok) begin
            p_idle: assert ($past(sel) || (bits == 0 && cmd == 0));
            p_command: assert (!($past(sel) && $past(bits) >= 8) || cmd == $past(cmd));
            c_write: cover (we);
            c_read: cover (bits == 6'd24 && !cmd[7]);
        end
        if (rst_n) begin
            p_quiet: assert (sel || (!we && !miso));
            p_bits: assert (bits <= 6'd24 && (bits >= 8 || (cmd >> bits) == 0));
            p_when: assert (!we || (cmd[7] && bits == 6'd23));
            p_once: assert (!f_wrote || (!we && bits == 6'd24));
            p_snapshot: assert (!(bits >= 8 && !cmd[7]) || miso == (sel && f_word[(16 - 1 - f_moved) & 15]));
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

// 寄存器表 Register table（data_bits=16）
module half_bridge_pwm_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [15:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [15:0]  wdata,  // 写什么 What to write
    output wire         ctrl_en,  // PWM 使能 PWM enable
    output wire         ctrl_clear,  // 写 1 清除故障封锁 Write 1 to clear the fault lock
    output wire [7:0]   top_val,  // 计数最大值，周期是它的 2 倍拍 Counter top; period is twice this in clocks
    output wire [7:0]   duty_val,  // 占空比 Duty
    output wire [7:0]   dead_val,  // 死区，几拍 Dead time in clocks
    input  wire         status_tripped  // 故障已封锁 Fault lock active
);
    reg ctrl_en_r;
    reg [7:0] top_val_r;
    reg [7:0] duty_val_r;
    reg [7:0] dead_val_r;
    reg [15:0] rd;
    always @* case (raddr)
        7'h00: rd = {14'd0, 1'd0, ctrl_en_r};
        7'h01: rd = {8'd0, top_val_r};
        7'h02: rd = {8'd0, duty_val_r};
        7'h03: rd = {8'd0, dead_val_r};
        7'h04: rd = {15'd0, status_tripped};
        default: rd = 16'd0;
    endcase
    assign rdata = rd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            ctrl_en_r <= 1'h0;
            top_val_r <= 8'hFF;
            duty_val_r <= 8'h0;
            dead_val_r <= 8'h32;
        end else begin
            if (we && waddr == 7'h00) ctrl_en_r <= wdata[0];
            if (we && waddr == 7'h01) top_val_r <= wdata[7:0];
            if (we && waddr == 7'h02) duty_val_r <= wdata[7:0];
            if (we && waddr == 7'h03) dead_val_r <= wdata[7:0];
        end
    assign ctrl_en = ctrl_en_r;
    assign ctrl_clear = (we && waddr == 7'h00) ? wdata[1] : 1'd0;
    assign top_val = top_val_r;
    assign duty_val = duty_val_r;
    assign dead_val = dead_val_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_ctrl_en: assert (ctrl_en == ($past(we && waddr == 7'd0) ? $past(wdata[0]) : $past(ctrl_en)));
            c_ctrl_en: cover (ctrl_en != $past(ctrl_en));
            p_top_val: assert (top_val == ($past(we && waddr == 7'd1) ? $past(wdata[7:0]) : $past(top_val)));
            c_top_val: cover (top_val != $past(top_val));
            p_duty_val: assert (duty_val == ($past(we && waddr == 7'd2) ? $past(wdata[7:0]) : $past(duty_val)));
            c_duty_val: cover (duty_val != $past(duty_val));
            p_dead_val: assert (dead_val == ($past(we && waddr == 7'd3) ? $past(wdata[7:0]) : $past(dead_val)));
            c_dead_val: cover (dead_val != $past(dead_val));
        end
        if (rst_n) begin
            p_ctrl_clear: assert (ctrl_clear == ((we && waddr == 7'd0) ? wdata[1] : 1'd0));
            p_read: assert ((raddr != 7'd0 || rdata == {14'd0, 1'd0, ctrl_en}) && (raddr != 7'd1 || rdata == {8'd0, top_val}) && (raddr != 7'd2 || rdata == {8'd0, duty_val}) && (raddr != 7'd3 || rdata == {8'd0, dead_val}) && (raddr != 7'd4 || rdata == {15'd0, status_tripped}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || raddr == 7'd2 || raddr == 7'd3 || raddr == 7'd4 || rdata == 16'd0);
        end
    end
`endif
endmodule

// 中心对齐 PWM Centre-aligned PWM（pairs=1、bits=8）
module half_bridge_pwm_gen (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         en,  // 使能 Enable
    input  wire         kill,  // 强制关断 Force everything off
    input  wire [7:0]   top,  // 计数最大值 Top of the count
    input  wire [7:0]   dead,  // 死区，几拍 Dead time in clocks
    input  wire [7:0]   duty,  // 占空比，一对接一对，低位是第 0 对 Duty values, pair 0 in the low bits
    output wire         hi,  // 上管 High side
    output wire         lo,  // 下管 Low side
    output wire         start  // 计数在 0，新一轮开始 Count is 0, a new period starts
);
    reg [7:0] cnt, top_r;    // 计数；这一轮用的最大值
    reg [7:0] dead_r;
    reg down;                  // 正在往下数
    wire fresh = !en || cnt == 8'd0;  // 这一拍换新值
    wire shut = !en || kill;
    assign start = en && cnt == 8'd0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin cnt <= 8'd0; top_r <= 8'd0; dead_r <= 8'd0; down <= 1'b0; end
        else begin
            if (fresh) begin top_r <= top; dead_r <= dead; end
            if (!en) begin cnt <= 8'd0; down <= 1'b0; end
            else if (cnt == 8'd0) begin cnt <= (top != 8'd0) ? 8'd1 : 8'd0; down <= 1'b0; end
            else if (down || cnt >= top_r) begin cnt <= cnt - 8'd1; down <= 1'b1; end
            else cnt <= cnt + 8'd1;
        end

    // 第 0 对
    reg [7:0] duty0;
    reg [7:0] wait0;          // 死区还剩几拍
    reg want0, hi0, lo0;
    wire raw0 = cnt < duty0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin duty0 <= 8'd0; wait0 <= 8'd0; want0 <= 1'b0; hi0 <= 1'b0; lo0 <= 1'b0; end
        else begin
            if (fresh) duty0 <= duty[7:0];
            if (shut || raw0 != want0) begin want0 <= raw0; wait0 <= dead_r; hi0 <= 1'b0; lo0 <= 1'b0; end
            else if (wait0 > 8'd1) begin wait0 <= wait0 - 8'd1; hi0 <= 1'b0; lo0 <= 1'b0; end
            else begin hi0 <= want0; lo0 <= ~want0; end
        end
    assign hi = {hi0};
    assign lo = {lo0};
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
`ifndef GUIDE
    wire f_seen = 1'b0;
`endif
    reg [8:0] f_rest0;  // 从外面数：到现在连续几拍两个都关
    reg [7:0] f_need0;  // 最近一次该留多少死区
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_rest0 <= 9'd0; f_need0 <= 8'd0; end
        else begin
            f_rest0 <= (hi0 | lo0) ? 9'd0 : (&f_rest0) ? f_rest0 : f_rest0 + 9'd1;
            if (shut || raw0 != want0) f_need0 <= dead_r;
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_dead: assert ((!((hi0 && !$past(hi0)) || (lo0 && !$past(lo0))) || ($past(f_rest0) + 10'd1 >= {2'b0, f_need0} && !$past(hi0) && !$past(lo0))));
            p_off: assert (!$past(shut) || (hi == 0 && lo == 0));
            p_shadow: assert ($past(fresh) || (top_r == $past(top_r) && dead_r == $past(dead_r)
                && (duty0 == $past(duty0))));
            p_count: assert ((cnt == $past(cnt) || cnt == $past(cnt) + 1 || cnt == $past(cnt) - 1 || !$past(en)));
            c_hi: cover (hi0);
            c_lo: cover (f_seen && lo0);
            c_dead: cover (f_seen && lo0 && $past(lo0) == 0 && f_need0 == 8'd3);
        end
        if (rst_n) begin
            p_never_both: assert ((hi & lo) == 0 && ((!hi0 || want0) && (!lo0 || !want0) && (!(hi0 || lo0) || wait0 <= 1)));
            p_wait: assert ((hi0 || lo0 || {2'b0, wait0} + {1'b0, f_rest0} >= {2'b0, f_need0}));
            p_top: assert (cnt <= top_r);
        end
    end
`ifdef GUIDE
    reg f_seen = 1'b0;
    always @(posedge clk) if (hi0) f_seen <= 1'b1;
    always @* begin assume (rst_n == f_past); assume (en); assume (!kill); assume (top == 6); assume (dead == 3); assume (duty == 4); end
`endif
`endif
endmodule

// 故障封锁 Fault lockout（ways=1、len_bits=4、outs=2）
module half_bridge_pwm_lock (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         fault,  // 故障信号，高有效 Fault inputs, active high
    input  wire [3:0]   len,  // 滤波长度 Filter length
    input  wire         clear,  // 清除 Clear
    input  wire [1:0]   d,  // 要管的输出 Outputs to guard
    output wire [1:0]   q,  // 管过的输出 Guarded outputs
    output wire         tripped,  // 已封锁 Locked
    output wire         which  // 是哪一路 Which fault
);
    reg s0, s1, held;  // 两级同步；封锁记录
    wire hit;
    reg [3:0] c0;  // 第 0 路：已经连续几拍
    assign hit = s1 && c0 >= len;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) c0 <= 4'd0;
        else if (!s1) c0 <= 4'd0;
        else if (c0 != {4{1'b1}}) c0 <= c0 + 4'd1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin s0 <= 1'd0; s1 <= 1'd0; held <= 1'd0; end
        else begin s0 <= fault; s1 <= s0; held <= hit | (clear ? 1'd0 : held); end
    assign which = held;
    assign tripped = |held;
    assign q = d & {2{~tripped}};
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg f_locked = 1'b0;
    always @(posedge clk) if (tripped) f_locked <= 1'b1;
    reg [8:0] f_run0;  // 从外面数：第 0 路故障连续几拍（同步以后）
    always @(posedge clk or negedge rst_n)
        if (!rst_n) f_run0 <= 9'd0;
        else f_run0 <= !s1 ? 9'd0 : (&f_run0) ? f_run0 : f_run0 + 9'd1;
    always @(posedge clk) begin
        if (f_ok) begin
            p_stay: assert ($past(clear) || (which & $past(which)) == $past(which));
            p_still: assert ((which & $past(hit)) == $past(hit));
            p_catch: assert ((!($past(s1) && $past(f_run0) >= $past(len)) || which));
            p_short: assert ((!(which && !$past(which)) || ($past(s1) && $past(f_run0) >= $past(len))));
            c_free: cover (f_locked && !tripped);
        end
        if (rst_n) begin
            p_off: assert (!tripped || q == 0);
            p_pass: assert (tripped || q == d);
            p_count: assert (s1 == s1 && (f_run0 >= 15 ? c0 == 15 : c0 == f_run0));
            c_lock: cover (tripped && len != 0);
        end
    end
`endif
endmodule

`default_nettype wire
