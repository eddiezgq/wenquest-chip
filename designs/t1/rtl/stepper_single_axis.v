// 单轴步进控制芯片 Single-axis stepper controller  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module stepper_single_axis (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire sclk,  // SPI 时钟 SPI clock
    input  wire cs_n,  // SPI 片选，低有效 SPI chip select, active low
    input  wire mosi,  // SPI 主机发、芯片收 SPI data in
    output wire miso,  // SPI 芯片发、主机收 SPI data out
    output wire step,  // 步进脉冲 Step pulse
    output wire dir,  // 方向 Direction
    output wire irq_n  // 发完中断，低有效 Done interrupt, active low
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire spi_miso;
    wire [6:0] spi_raddr;
    wire spi_we;
    wire [6:0] spi_waddr;
    wire [15:0] spi_wdata;
    wire gen_step;
    wire gen_dir;
    wire gen_busy;
    wire gen_done;
    wire [15:0] gen_left;
    wire irq_pend;
    wire irq_irq;
    wire [15:0] regs_rdata;
    wire [15:0] regs_count_pulses;
    wire [15:0] regs_high_clocks;
    wire [15:0] regs_low_clocks;
    wire regs_dir_value;
    wire regs_start_go;
    wire regs_status_clear;

    // 复位与时钟节拍 Reset and clock tick
    stepper_single_axis_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SPI 从机 SPI slave
    stepper_single_axis_spi spi (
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

    // 步进脉冲 Step pulse generator
    stepper_single_axis_gen gen (
        .clk(clk),
        .rst_n(rst_rst_out),
        .start(regs_start_go),
        .stop(1'd0),
        .dir_in(regs_dir_value),
        .count(regs_count_pulses),
        .setup(16'd250),
        .high(regs_high_clocks),
        .low(regs_low_clocks),
        .step(gen_step),
        .dir(gen_dir),
        .busy(gen_busy),
        .done(gen_done),
        .left(gen_left)
    );

    // 中断汇总 Interrupt collector
    stepper_single_axis_irq irq (
        .clk(clk),
        .rst_n(rst_rst_out),
        .evt(gen_done),
        .mask(1'd1),
        .clr(regs_status_clear),
        .pend(irq_pend),
        .irq(irq_irq)
    );

    // 寄存器表 Register table
    stepper_single_axis_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(spi_raddr),
        .we(spi_we),
        .waddr(spi_waddr),
        .wdata(spi_wdata),
        .status_busy(gen_busy),
        .status_done(irq_pend),
        .rdata(regs_rdata),
        .count_pulses(regs_count_pulses),
        .high_clocks(regs_high_clocks),
        .low_clocks(regs_low_clocks),
        .dir_value(regs_dir_value),
        .start_go(regs_start_go),
        .status_clear(regs_status_clear)
    );

    assign miso = spi_miso;
    assign step = gen_step;
    assign dir = gen_dir;
    assign irq_n = ~irq_irq;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module stepper_single_axis_rst (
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
module stepper_single_axis_spi (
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

// 步进脉冲 Step pulse generator（count_bits=16、time_bits=16）
module stepper_single_axis_gen (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         start,  // 启动 Start
    input  wire         stop,  // 叫停 Stop
    input  wire         dir_in,  // 方向 Direction
    input  wire [15:0]  count,  // 发几个脉冲 Number of pulses
    input  wire [15:0]  setup,  // 方向提前几拍 Direction setup time
    input  wire [15:0]  high,  // 高电平几拍 High time
    input  wire [15:0]  low,  // 低电平几拍 Low time
    output wire         step,  // 脉冲 Step pulse
    output wire         dir,  // 方向 Direction
    output wire         busy,  // 正在发 Running
    output wire         done,  // 发完或停下，出一拍 Finished or stopped, one clock
    output wire [15:0]  left  // 还剩几个 Pulses left
);
    localparam [1:0] IDLE = 2'd0, SETUP = 2'd1, HIGH = 2'd2, LOW = 2'd3;
    reg [1:0] st;
    reg [15:0] t, high_r, low_r;  // 倒计时；这一趟用的高、低时间
    reg [15:0] left_r;
    reg dir_r, stop_r, done_r;
    wire last = t == 16'd1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= IDLE; t <= 16'd1; high_r <= 16'd1; low_r <= 16'd1; left_r <= 16'd0;
            dir_r <= 1'b0; stop_r <= 1'b0; done_r <= 1'b0;
        end else begin
            done_r <= 1'b0;
            if (st == IDLE) begin
                stop_r <= 1'b0;
                if (start && count != 16'd0) begin
                    st <= SETUP; dir_r <= dir_in; left_r <= count;
                    t <= (setup == 16'd0) ? 16'd1 : setup;
                    high_r <= (high == 16'd0) ? 16'd1 : high;
                    low_r <= (low == 16'd0) ? 16'd1 : low;
                end
            end else begin
                if (stop) stop_r <= 1'b1;
                if (!last) t <= t - 16'd1;
                else case (st)
                    HIGH: begin st <= LOW; t <= low_r; left_r <= left_r - 16'd1; end
                    default:  // 摆好方向以后，或者一个脉冲发完以后
                        if (left_r == 16'd0 || stop_r) begin st <= IDLE; done_r <= 1'b1; end
                        else begin st <= HIGH; t <= high_r; end
                endcase
            end
        end
    assign step = st == HIGH;
    assign dir = dir_r;
    assign busy = st != IDLE;
    assign done = done_r;
    assign left = left_r;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);
    reg [15:0] f_all, f_sent;      // 总数；从外面数的上升沿个数
    reg [16:0] f_same, f_setup;    // 引脚保持现在的样子几拍了；这一趟的方向提前量
    reg f_was, f_halt;
    wire f_go = !busy && start && count != 0;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_all <= 0; f_sent <= 0; f_same <= 0; f_setup <= 1; f_was <= 1'b0; f_halt <= 1'b0; end
        else begin
            f_was <= step;
            if (f_go) begin f_all <= count; f_sent <= 0; f_same <= 0; f_setup <= setup == 0 ? 1 : setup; f_halt <= 1'b0; end
            else begin
                if (step && !f_was) f_sent <= f_sent + 1;
                f_same <= !busy ? f_same : step != f_was ? 1 : f_same + 1;
                if (busy && stop) f_halt <= 1'b1;
            end
        end
    wire [15:0] f_now = f_sent + (step && !f_was);  // 算上这一拍刚起来的
    wire [16:0] f_held = step != f_was ? 0 : f_same;  // 这一拍之前，已经这样几拍
    wire [16:0] f_goal = st == SETUP ? f_setup : st == HIGH ? high_r : low_r;
    always @(posedge clk) begin
        if (f_ok) begin
            p_total: assert (!done || f_halt || f_now == f_all);
            p_high: assert (!(f_was && !step) || $past(f_held) + 1 == high_r);
            p_low: assert (!(step && !f_was && f_sent != 0) || $past(f_held) + 1 == low_r);
            p_lead: assert (!(step && !f_was && f_sent == 0) || $past(f_held) + 1 == f_setup);
            p_dir: assert (!($past(busy) && busy) || dir == $past(dir));
            c_two: cover (done && f_now == 2);
            c_stop: cover (done && f_now == 1 && f_all == 2);
        end
        if (rst_n) begin
            p_quiet: assert (busy || !step);
            p_sum: assert (!busy || (f_now + left == f_all + step && f_halt == stop_r && (!step || left != 0) && left <= f_all));
            p_time: assert (t != 0 && high_r != 0 && low_r != 0 && (!busy || (st == HIGH) == step)
                && (!busy || (f_held + t == f_goal && f_held < f_goal))
                && (st != SETUP || (f_now == 0 && !f_was)) && (st != LOW || f_now != 0)
                && (!done || (!busy && (f_halt || left == 0) && f_now + left == f_all)) && (busy || !f_was));
        end
    end
`ifdef GUIDE
    always @* begin assume (rst_n == f_past); assume (count == 2); assume (setup == 2); assume (high == 2); assume (low == 1); end
`endif
`endif
endmodule

// 中断汇总 Interrupt collector（ways=1）
module stepper_single_axis_irq (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         evt,  // 事件 Events
    input  wire         mask,  // 开哪几路，1 是开 Enabled events, 1 = on
    input  wire         clr,  // 清除哪几路 Clear
    output wire         pend,  // 记着的事件 Kept events
    output wire         irq  // 中断 Interrupt
);
    reg held;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) held <= 1'd0;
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

// 寄存器表 Register table（data_bits=16）
module stepper_single_axis_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [15:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [15:0]  wdata,  // 写什么 What to write
    output wire [15:0]  count_pulses,  // 要发几个脉冲 Number of pulses
    output wire [15:0]  high_clocks,  // 高电平时间，单位是时钟拍（20 ns） High time in clock cycles (20 ns)
    output wire [15:0]  low_clocks,  // 低电平时间，单位是时钟拍（20 ns） Low time in clock cycles (20 ns)
    output wire         dir_value,  // 方向 Direction
    output wire         start_go,  // 写 1 启动 Write 1 to start
    input  wire         status_busy,  // 正在发 Sending
    input  wire         status_done,  // 已发完，中断记着 Finished, interrupt pending
    output wire         status_clear  // 写 1 清除中断 Write 1 to clear the interrupt
);
    reg [15:0] count_pulses_r;
    reg [15:0] high_clocks_r;
    reg [15:0] low_clocks_r;
    reg dir_value_r;
    reg [15:0] rd;
    always @* case (raddr)
        7'h00: rd = {count_pulses_r};
        7'h01: rd = {high_clocks_r};
        7'h02: rd = {low_clocks_r};
        7'h03: rd = {15'd0, dir_value_r};
        7'h04: rd = {15'd0, 1'd0};
        7'h05: rd = {7'd0, 1'd0, 6'd0, status_done, status_busy};
        default: rd = 16'd0;
    endcase
    assign rdata = rd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            count_pulses_r <= 16'h0;
            high_clocks_r <= 16'hFA;
            low_clocks_r <= 16'hFA;
            dir_value_r <= 1'h0;
        end else begin
            if (we && waddr == 7'h00) count_pulses_r <= wdata[15:0];
            if (we && waddr == 7'h01) high_clocks_r <= wdata[15:0];
            if (we && waddr == 7'h02) low_clocks_r <= wdata[15:0];
            if (we && waddr == 7'h03) dir_value_r <= wdata[0];
        end
    assign count_pulses = count_pulses_r;
    assign high_clocks = high_clocks_r;
    assign low_clocks = low_clocks_r;
    assign dir_value = dir_value_r;
    assign start_go = (we && waddr == 7'h04) ? wdata[0] : 1'd0;
    assign status_clear = (we && waddr == 7'h05) ? wdata[8] : 1'd0;
`ifdef FORMAL
    // 形式验证的性质，综合时不用 formal properties, not synthesised
    reg f_past = 1'b0, f_rst = 1'b0;
    always @(posedge clk) begin f_past <= 1'b1; f_rst <= rst_n; end
    wire f_ok = f_past & f_rst & rst_n;
    initial assume (!rst_n);

    always @(posedge clk) begin
        if (f_ok) begin
            p_count_pulses: assert (count_pulses == ($past(we && waddr == 7'd0) ? $past(wdata[15:0]) : $past(count_pulses)));
            c_count_pulses: cover (count_pulses != $past(count_pulses));
            p_high_clocks: assert (high_clocks == ($past(we && waddr == 7'd1) ? $past(wdata[15:0]) : $past(high_clocks)));
            c_high_clocks: cover (high_clocks != $past(high_clocks));
            p_low_clocks: assert (low_clocks == ($past(we && waddr == 7'd2) ? $past(wdata[15:0]) : $past(low_clocks)));
            c_low_clocks: cover (low_clocks != $past(low_clocks));
            p_dir_value: assert (dir_value == ($past(we && waddr == 7'd3) ? $past(wdata[0]) : $past(dir_value)));
            c_dir_value: cover (dir_value != $past(dir_value));
        end
        if (rst_n) begin
            p_start_go: assert (start_go == ((we && waddr == 7'd4) ? wdata[0] : 1'd0));
            p_status_clear: assert (status_clear == ((we && waddr == 7'd5) ? wdata[8] : 1'd0));
            p_read: assert ((raddr != 7'd0 || rdata == {count_pulses}) && (raddr != 7'd1 || rdata == {high_clocks}) && (raddr != 7'd2 || rdata == {low_clocks}) && (raddr != 7'd3 || rdata == {15'd0, dir_value}) && (raddr != 7'd4 || rdata == {15'd0, 1'd0}) && (raddr != 7'd5 || rdata == {7'd0, 1'd0, 6'd0, status_done, status_busy}));
            p_none: assert (raddr == 7'd0 || raddr == 7'd1 || raddr == 7'd2 || raddr == 7'd3 || raddr == 7'd4 || raddr == 7'd5 || rdata == 16'd0);
        end
    end
`endif
endmodule

`default_nettype wire
