// WQ-PWM3 三相 PWM 芯片 WQ-PWM3 three-phase PWM  A
// 示例设计，未流片，未经硅验证 Example design: not taped out, not proven in silicon
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module wq_pwm3 (
    input  wire clk,  // 时钟 50 MHz 50 MHz clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire sclk,  // SPI 时钟，不超过 5 MHz SPI clock, up to 5 MHz
    input  wire cs_n,  // SPI 片选，低有效 SPI chip select, active low
    input  wire mosi,  // SPI 主机发、芯片收 SPI data in
    output wire miso,  // SPI 芯片发、主机收 SPI data out
    input  wire fault_n,  // 驱动器故障，低有效 Gate driver fault, active low
    output wire ah,  // A 相上管 Phase A high side
    output wire al,  // A 相下管 Phase A low side
    output wire bh,  // B 相上管 Phase B high side
    output wire bl,  // B 相下管 Phase B low side
    output wire ch,  // C 相上管 Phase C high side
    output wire cl,  // C 相下管 Phase C low side
    output wire irq_n  // 中断，低有效 Interrupt, active low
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
    wire regs_fault_clear;
    wire [9:0] regs_top_top;
    wire [7:0] regs_dead_dead;
    wire [9:0] regs_dutya_d;
    wire [9:0] regs_dutyb_d;
    wire [9:0] regs_dutyc_d;
    wire [3:0] regs_filter_len;
    wire regs_irqen_period;
    wire regs_irqen_fault;
    wire [1:0] regs_irq_clear;
    wire [2:0] pwm_hi;
    wire [2:0] pwm_lo;
    wire pwm_start;
    wire [5:0] lock_q;
    wire lock_tripped;
    wire lock_which;
    wire [1:0] irq_pend;
    wire irq_irq;

    // 复位与时钟节拍 Reset and clock tick
    wq_pwm3_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SPI 从机 SPI slave
    wq_pwm3_spi spi (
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
    wq_pwm3_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(spi_raddr),
        .we(spi_we),
        .waddr(spi_waddr),
        .wdata(spi_wdata),
        .fault_locked(lock_tripped),
        .irq_pend(irq_pend),
        .rdata(regs_rdata),
        .ctrl_en(regs_ctrl_en),
        .fault_clear(regs_fault_clear),
        .top_top(regs_top_top),
        .dead_dead(regs_dead_dead),
        .dutya_d(regs_dutya_d),
        .dutyb_d(regs_dutyb_d),
        .dutyc_d(regs_dutyc_d),
        .filter_len(regs_filter_len),
        .irqen_period(regs_irqen_period),
        .irqen_fault(regs_irqen_fault),
        .irq_clear(regs_irq_clear)
    );

    // 中心对齐 PWM Centre-aligned PWM
    wq_pwm3_pwm pwm (
        .clk(clk),
        .rst_n(rst_rst_out),
        .en(regs_ctrl_en),
        .kill(lock_tripped),
        .top(regs_top_top),
        .dead(regs_dead_dead),
        .duty({regs_dutyc_d, regs_dutyb_d, regs_dutya_d}),
        .hi(pwm_hi),
        .lo(pwm_lo),
        .start(pwm_start)
    );

    // 故障封锁 Fault lockout
    wq_pwm3_lock lock (
        .clk(clk),
        .rst_n(rst_rst_out),
        .fault(~fault_n),
        .len(regs_filter_len),
        .clear(regs_fault_clear),
        .d({pwm_lo[2], pwm_hi[2], pwm_lo[1], pwm_hi[1], pwm_lo[0], pwm_hi[0]}),
        .q(lock_q),
        .tripped(lock_tripped),
        .which(lock_which)
    );

    // 中断汇总 Interrupt collector
    wq_pwm3_irq irq (
        .clk(clk),
        .rst_n(rst_rst_out),
        .evt({lock_tripped, pwm_start}),
        .mask({regs_irqen_fault, regs_irqen_period}),
        .clr(regs_irq_clear),
        .pend(irq_pend),
        .irq(irq_irq)
    );

    assign miso = spi_miso;
    assign ah = lock_q[0];
    assign al = lock_q[1];
    assign bh = lock_q[2];
    assign bl = lock_q[3];
    assign ch = lock_q[4];
    assign cl = lock_q[5];
    assign irq_n = ~irq_irq;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module wq_pwm3_rst (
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

// SPI 从机 SPI slave（mode=0、data_bits=16）
module wq_pwm3_spi (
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
        if (!rst_n) begin ssck <= 2'b00; scs <= 2'b11; smo <= 2'b00; end
        else begin ssck <= {ssck[0], sclk}; scs <= {scs[0], cs_n}; smo <= {smo[0], mosi}; end
    wire rise = ~ssck[1] & ssck[0], fall = ssck[1] & ~ssck[0];
    wire take = rise, give = fall;  // 模式 0：在哪个沿收、哪个沿换下一位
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
module wq_pwm3_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [15:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [15:0]  wdata,  // 写什么 What to write
    output wire         ctrl_en,  // PWM 使能 PWM enable
    input  wire         fault_locked,  // 已封锁 Locked out
    output wire         fault_clear,  // 写 1 解除封锁（故障还在则无效） Write 1 to clear, no effect while the fault is present
    output wire [9:0]   top_top,  // 计数最大值：周期是它的 2 倍拍；默认 25 kHz Top of the count, period is twice this many clocks; default 25 kHz
    output wire [7:0]   dead_dead,  // 死区，几拍；默认 1 微秒 Dead time in clocks, default 1 us
    output wire [9:0]   dutya_d,  // A 相占空比 Phase A duty
    output wire [9:0]   dutyb_d,  // B 相占空比 Phase B duty
    output wire [9:0]   dutyc_d,  // C 相占空比 Phase C duty
    output wire [3:0]   filter_len,  // 故障滤波：连续 N+1 拍才算 Fault filter: must last N+1 clocks
    output wire         irqen_period,  // 每个周期开始出中断 Interrupt at each period start
    output wire         irqen_fault,  // 封锁时出中断 Interrupt on lockout
    input  wire [1:0]   irq_pend,  // 记着的中断：0 周期、1 封锁 Pending: 0 period, 1 lockout
    output wire [1:0]   irq_clear  // 写 1 清除对应的中断 Write 1 to clear
);
    reg ctrl_en_r;
    reg [9:0] top_top_r;
    reg [7:0] dead_dead_r;
    reg [9:0] dutya_d_r;
    reg [9:0] dutyb_d_r;
    reg [9:0] dutyc_d_r;
    reg [3:0] filter_len_r;
    reg irqen_period_r;
    reg irqen_fault_r;
    reg [15:0] rd;
    always @* case (raddr)
        7'h00: rd = {16'h5057};
        7'h01: rd = {15'd0, ctrl_en_r};
        7'h02: rd = {7'd0, 1'd0, 7'd0, fault_locked};
        7'h03: rd = {6'd0, top_top_r};
        7'h04: rd = {8'd0, dead_dead_r};
        7'h05: rd = {6'd0, dutya_d_r};
        7'h06: rd = {6'd0, dutyb_d_r};
        7'h07: rd = {6'd0, dutyc_d_r};
        7'h08: rd = {12'd0, filter_len_r};
        7'h09: rd = {14'd0, irqen_fault_r, irqen_period_r};
        7'h0A: rd = {6'd0, 2'd0, 6'd0, irq_pend};
        default: rd = 16'd0;
    endcase
    assign rdata = rd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            ctrl_en_r <= 1'h0;
            top_top_r <= 10'h3E8;
            dead_dead_r <= 8'h32;
            dutya_d_r <= 10'h0;
            dutyb_d_r <= 10'h0;
            dutyc_d_r <= 10'h0;
            filter_len_r <= 4'h4;
            irqen_period_r <= 1'h0;
            irqen_fault_r <= 1'h0;
        end else begin
            if (we && waddr == 7'h01) ctrl_en_r <= wdata[0];
            if (we && waddr == 7'h03) top_top_r <= wdata[9:0];
            if (we && waddr == 7'h04) dead_dead_r <= wdata[7:0];
            if (we && waddr == 7'h05) dutya_d_r <= wdata[9:0];
            if (we && waddr == 7'h06) dutyb_d_r <= wdata[9:0];
            if (we && waddr == 7'h07) dutyc_d_r <= wdata[9:0];
            if (we && waddr == 7'h08) filter_len_r <= wdata[3:0];
            if (we && waddr == 7'h09) irqen_period_r <= wdata[0];
            if (we && waddr == 7'h09) irqen_fault_r <= wdata[1];
        end
    assign ctrl_en = ctrl_en_r;
    assign fault_clear = (we && waddr == 7'h02) ? wdata[8] : 1'd0;
    assign top_top = top_top_r;
    assign dead_dead = dead_dead_r;
    assign dutya_d = dutya_d_r;
    assign dutyb_d = dutyb_d_r;
    assign dutyc_d = dutyc_d_r;
    assign filter_len = filter_len_r;
    assign irqen_period = irqen_period_r;
    assign irqen_fault = irqen_fault_r;
    assign irq_clear = (we && waddr == 7'h0A) ? wdata[9:8] : 2'd0;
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
            p_top_top: assert (top_top == ($past(we && waddr == 7'd3) ? $past(wdata[9:0]) : $past(top_top)));
            c_top_top: cover (top_top != $past(top_top));
            p_dead_dead: assert (dead_dead == ($past(we && waddr == 7'd4) ? $past(wdata[7:0]) : $past(dead_dead)));
            c_dead_dead: cover (dead_dead != $past(dead_dead));
            p_dutya_d: assert (dutya_d == ($past(we && waddr == 7'd5) ? $past(wdata[9:0]) : $past(dutya_d)));
            c_dutya_d: cover (dutya_d != $past(dutya_d));
            p_dutyb_d: assert (dutyb_d == ($past(we && waddr == 7'd6) ? $past(wdata[9:0]) : $past(dutyb_d)));
            c_dutyb_d: cover (dutyb_d != $past(dutyb_d));
            p_dutyc_d: assert (dutyc_d == ($past(we && waddr == 7'd7) ? $past(wdata[9:0]) : $past(dutyc_d)));
            c_dutyc_d: cover (dutyc_d != $past(dutyc_d));
            p_filter_len: assert (filter_len == ($past(we && waddr == 7'd8) ? $past(wdata[3:0]) : $past(filter_len)));
            c_filter_len: cover (filter_len != $past(filter_len));
            p_irqen_period: assert (irqen_period == ($past(we && waddr == 7'd9) ? $past(wdata[0]) : $past(irqen_period)));
            c_irqen_period: cover (irqen_period != $past(irqen_period));
            p_irqen_fault: assert (irqen_fault == ($past(we && waddr == 7'd9) ? $past(wdata[1]) : $past(irqen_fault)));
            c_irqen_fault: cover (irqen_fault != $past(irqen_fault));
        end
        if (rst_n) begin
            p_fault_clear: assert (fault_clear == ((we && waddr == 7'd2) ? wdata[8] : 1'd0));
            p_irq_clear: assert (irq_clear == ((we && waddr == 7'd10) ? wdata[9:8] : 2'd0));
            p_read: assert ((raddr != 7'd0 || rdata == {16'h5057}) && (raddr != 7'd1 || rdata == {15'd0, ctrl_en}) && (raddr != 7'd2 || rdata == {7'd0, 1'd0, 7'd0, fault_locked}) && (raddr != 7'd3 || rdata == {6'd0, top_top}) && (raddr != 7'd4 || rdata == {8'd0, dead_dead}) && (raddr != 7'd5 || rdata == {6'd0, dutya_d}) && (raddr != 7'd6 || rdata == {6'd0, dutyb_d}) && (raddr != 7'd7 || rdata == {6'd0, dutyc_d}) && (raddr != 7'd8 || rdata == {12'd0, filter_len}) && (raddr != 7'd9 || rdata == {14'd0, irqen_fault, irqen_period}) && (raddr != 7'd10 || rdata == {6'd0, 2'd0, 6'd0, irq_pend}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || raddr == 7'd2 || raddr == 7'd3 || raddr == 7'd4 || raddr == 7'd5 || raddr == 7'd6 || raddr == 7'd7 || raddr == 7'd8 || raddr == 7'd9 || raddr == 7'd10 || rdata == 16'd0);
        end
    end
`endif
endmodule

// 中心对齐 PWM Centre-aligned PWM（pairs=3、bits=10）
module wq_pwm3_pwm (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         en,  // 使能 Enable
    input  wire         kill,  // 强制关断 Force everything off
    input  wire [9:0]   top,  // 计数最大值 Top of the count
    input  wire [7:0]   dead,  // 死区，几拍 Dead time in clocks
    input  wire [29:0]  duty,  // 占空比，一对接一对，低位是第 0 对 Duty values, pair 0 in the low bits
    output wire [2:0]   hi,  // 上管 High side
    output wire [2:0]   lo,  // 下管 Low side
    output wire         start  // 计数在 0，新一轮开始 Count is 0, a new period starts
);
    reg [9:0] cnt, top_r;    // 计数；这一轮用的最大值
    reg [7:0] dead_r;
    reg down;                  // 正在往下数
    wire fresh = !en || cnt == 10'd0;  // 这一拍换新值
    wire shut = !en || kill;
    assign start = en && cnt == 10'd0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin cnt <= 10'd0; top_r <= 10'd0; dead_r <= 8'd0; down <= 1'b0; end
        else begin
            if (fresh) begin top_r <= top; dead_r <= dead; end
            if (!en) begin cnt <= 10'd0; down <= 1'b0; end
            else if (cnt == 10'd0) begin cnt <= (top != 10'd0) ? 10'd1 : 10'd0; down <= 1'b0; end
            else if (down || cnt >= top_r) begin cnt <= cnt - 10'd1; down <= 1'b1; end
            else cnt <= cnt + 10'd1;
        end

    // 第 0 对
    reg [9:0] duty0;
    reg [7:0] wait0;          // 死区还剩几拍
    reg want0, hi0, lo0;
    wire raw0 = cnt < duty0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin duty0 <= 10'd0; wait0 <= 8'd0; want0 <= 1'b0; hi0 <= 1'b0; lo0 <= 1'b0; end
        else begin
            if (fresh) duty0 <= duty[9:0];
            if (shut || raw0 != want0) begin want0 <= raw0; wait0 <= dead_r; hi0 <= 1'b0; lo0 <= 1'b0; end
            else if (wait0 > 8'd1) begin wait0 <= wait0 - 8'd1; hi0 <= 1'b0; lo0 <= 1'b0; end
            else begin hi0 <= want0; lo0 <= ~want0; end
        end

    // 第 1 对
    reg [9:0] duty1;
    reg [7:0] wait1;          // 死区还剩几拍
    reg want1, hi1, lo1;
    wire raw1 = cnt < duty1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin duty1 <= 10'd0; wait1 <= 8'd0; want1 <= 1'b0; hi1 <= 1'b0; lo1 <= 1'b0; end
        else begin
            if (fresh) duty1 <= duty[19:10];
            if (shut || raw1 != want1) begin want1 <= raw1; wait1 <= dead_r; hi1 <= 1'b0; lo1 <= 1'b0; end
            else if (wait1 > 8'd1) begin wait1 <= wait1 - 8'd1; hi1 <= 1'b0; lo1 <= 1'b0; end
            else begin hi1 <= want1; lo1 <= ~want1; end
        end

    // 第 2 对
    reg [9:0] duty2;
    reg [7:0] wait2;          // 死区还剩几拍
    reg want2, hi2, lo2;
    wire raw2 = cnt < duty2;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin duty2 <= 10'd0; wait2 <= 8'd0; want2 <= 1'b0; hi2 <= 1'b0; lo2 <= 1'b0; end
        else begin
            if (fresh) duty2 <= duty[29:20];
            if (shut || raw2 != want2) begin want2 <= raw2; wait2 <= dead_r; hi2 <= 1'b0; lo2 <= 1'b0; end
            else if (wait2 > 8'd1) begin wait2 <= wait2 - 8'd1; hi2 <= 1'b0; lo2 <= 1'b0; end
            else begin hi2 <= want2; lo2 <= ~want2; end
        end
    assign hi = {hi2, hi1, hi0};
    assign lo = {lo2, lo1, lo0};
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
    reg [8:0] f_rest1;  // 从外面数：到现在连续几拍两个都关
    reg [7:0] f_need1;  // 最近一次该留多少死区
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_rest1 <= 9'd0; f_need1 <= 8'd0; end
        else begin
            f_rest1 <= (hi1 | lo1) ? 9'd0 : (&f_rest1) ? f_rest1 : f_rest1 + 9'd1;
            if (shut || raw1 != want1) f_need1 <= dead_r;
        end
    reg [8:0] f_rest2;  // 从外面数：到现在连续几拍两个都关
    reg [7:0] f_need2;  // 最近一次该留多少死区
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_rest2 <= 9'd0; f_need2 <= 8'd0; end
        else begin
            f_rest2 <= (hi2 | lo2) ? 9'd0 : (&f_rest2) ? f_rest2 : f_rest2 + 9'd1;
            if (shut || raw2 != want2) f_need2 <= dead_r;
        end
    always @(posedge clk) begin
        if (f_ok) begin
            p_dead: assert ((!((hi0 && !$past(hi0)) || (lo0 && !$past(lo0))) || ($past(f_rest0) + 10'd1 >= {2'b0, f_need0} && !$past(hi0) && !$past(lo0)))
                && (!((hi1 && !$past(hi1)) || (lo1 && !$past(lo1))) || ($past(f_rest1) + 10'd1 >= {2'b0, f_need1} && !$past(hi1) && !$past(lo1)))
                && (!((hi2 && !$past(hi2)) || (lo2 && !$past(lo2))) || ($past(f_rest2) + 10'd1 >= {2'b0, f_need2} && !$past(hi2) && !$past(lo2))));
            p_off: assert (!$past(shut) || (hi == 0 && lo == 0));
            p_shadow: assert ($past(fresh) || (top_r == $past(top_r) && dead_r == $past(dead_r)
                && (duty0 == $past(duty0))
                && (duty1 == $past(duty1))
                && (duty2 == $past(duty2))));
            p_count: assert ((cnt == $past(cnt) || cnt == $past(cnt) + 1 || cnt == $past(cnt) - 1 || !$past(en)));
            c_hi: cover (hi0);
            c_lo: cover (f_seen && lo0);
            c_dead: cover (f_seen && lo0 && $past(lo0) == 0 && f_need0 == 8'd3);
        end
        if (rst_n) begin
            p_never_both: assert ((hi & lo) == 0 && ((!hi0 || want0) && (!lo0 || !want0) && (!(hi0 || lo0) || wait0 <= 1))
                && ((!hi1 || want1) && (!lo1 || !want1) && (!(hi1 || lo1) || wait1 <= 1))
                && ((!hi2 || want2) && (!lo2 || !want2) && (!(hi2 || lo2) || wait2 <= 1)));
            p_wait: assert ((hi0 || lo0 || {2'b0, wait0} + {1'b0, f_rest0} >= {2'b0, f_need0})
                && (hi1 || lo1 || {2'b0, wait1} + {1'b0, f_rest1} >= {2'b0, f_need1})
                && (hi2 || lo2 || {2'b0, wait2} + {1'b0, f_rest2} >= {2'b0, f_need2}));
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

// 故障封锁 Fault lockout（ways=1、len_bits=4、outs=6）
module wq_pwm3_lock (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         fault,  // 故障信号，高有效 Fault inputs, active high
    input  wire [3:0]   len,  // 滤波长度 Filter length
    input  wire         clear,  // 清除 Clear
    input  wire [5:0]   d,  // 要管的输出 Outputs to guard
    output wire [5:0]   q,  // 管过的输出 Guarded outputs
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
    assign q = d & {6{~tripped}};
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

// 中断汇总 Interrupt collector（ways=2）
module wq_pwm3_irq (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [1:0]   evt,  // 事件 Events
    input  wire [1:0]   mask,  // 开哪几路，1 是开 Enabled events, 1 = on
    input  wire [1:0]   clr,  // 清除哪几路 Clear
    output wire [1:0]   pend,  // 记着的事件 Kept events
    output wire         irq  // 中断 Interrupt
);
    reg [1:0] held;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) held <= 2'd0;
        else held <= (held & ~clr) | evt;
    assign pend = held;
    assign irq = |(held & mask);
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_keep: assert (($past(pend) & ~$past(clr) & ~pend) == 0);
            p_catch: assert (($past(evt) & ~pend) == 0);
            p_clear: assert (($past(clr) & ~$past(evt) & pend) == 0);
            p_true: assert ((pend & ~$past(pend) & ~$past(evt)) == 0);
            c_irq: cover (irq);
        end
        if (rst_n) p_mask: assert (irq == ((pend & mask) != 0));
    end
`endif
endmodule

`default_nettype wire
