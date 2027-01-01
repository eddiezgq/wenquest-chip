// SSI 编码器转 I²C 芯片 SSI encoder to I²C reader  A
// 示例设计，未流片，未经硅验证；AI 起草，由人确认 Example design: not taped out, not proven in silicon; drafted by AI, confirmed by a person
// 由 design.yaml 生成，不要手改：python -m wqchip.chip  generated from design.yaml, do not edit
`default_nettype none

module ssi_i2c_reader (
    input  wire clk,  // 时钟 50 MHz Clock
    input  wire rst_n,  // 复位，低有效 Reset, active low
    input  wire scl,  // I²C 时钟线 I²C clock
    input  wire sda,  // I²C 数据线输入 I²C data input
    output wire sda_low,  // 为 1 时外接开漏管把 I²C 数据线拉低 When 1, the external open-drain transistor pulls SDA low
    output wire ssi_clk,  // 给编码器的 SSI 时钟 SSI clock to encoder
    input  wire ssi_data  // 编码器来的 SSI 数据 SSI data from encoder
);
    wire rst_in = rst_n;  // 复位，低有效 reset, active low
    wire rst_rst_out;
    wire rst_tick;
    wire ssi_sck;
    wire [23:0] ssi_q;
    wire ssi_valid;
    wire ssi_busy;
    wire i2c_sda_low;
    wire [6:0] i2c_raddr;
    wire i2c_we;
    wire [6:0] i2c_waddr;
    wire [31:0] i2c_wdata;
    wire [31:0] regs_rdata;

    // 复位与时钟节拍 Reset and clock tick
    ssi_i2c_reader_rst rst (
        .clk(clk),
        .rst_n(rst_in),
        .rst_out(rst_rst_out),
        .tick(rst_tick)
    );

    // SSI 主机 SSI master
    ssi_i2c_reader_ssi ssi (
        .clk(clk),
        .rst_n(rst_rst_out),
        .start(1'd1),
        .sdi(ssi_data),
        .half(12'd50),
        .gap(12'd1250),
        .sck(ssi_sck),
        .q(ssi_q),
        .valid(ssi_valid),
        .busy(ssi_busy)
    );

    // I²C 从机 I2C slave
    ssi_i2c_reader_i2c i2c (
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

    // 寄存器表 Register table
    ssi_i2c_reader_regs regs (
        .clk(clk),
        .rst_n(rst_rst_out),
        .raddr(i2c_raddr),
        .we(i2c_we),
        .waddr(i2c_waddr),
        .wdata(i2c_wdata),
        .position_value(ssi_q),
        .rdata(regs_rdata)
    );

    assign sda_low = i2c_sda_low;
    assign ssi_clk = ssi_sck;
endmodule

// 复位与时钟节拍 Reset and clock tick（stages=2、div=1）
module ssi_i2c_reader_rst (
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

// SSI 主机 SSI master（bits=24、code=binary、time_bits=12）
module ssi_i2c_reader_ssi (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire         start,  // 启动 Start
    input  wire         sdi,  // 编码器来的数据 Data from the encoder
    input  wire [11:0]  half,  // 半周期几拍 Half period
    input  wire [11:0]  gap,  // 收完等几拍 Rest after a reading
    output wire         sck,  // 给编码器的时钟 Clock to the encoder
    output wire [23:0]  q,  // 读数 Reading
    output wire         valid,  // 有新读数，出一拍 New reading, one clock
    output wire         busy  // 正在读 Reading
);
    localparam [1:0] IDLE = 2'd0, LOW = 2'd1, HIGH = 2'd2, REST = 2'd3;
    reg [1:0] st, sd;          // 状态；数据的两级同步
    reg [11:0] t, half_r;
    reg [5:0] n;               // 已收几位
    reg [23:0] sh, q_r;
    reg valid_r;
    wire [23:0] word;         // 换成二进制
    assign word = sh;
    wire last = t == 12'd1;
    wire [11:0] half_1 = (half == 12'd0) ? 12'd1 : half;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            st <= IDLE; sd <= 2'b00; t <= 12'd1; half_r <= 12'd1; n <= 6'd0; sh <= 24'd0; q_r <= 24'd0; valid_r <= 1'b0;
        end else begin
            sd <= {sd[0], sdi};
            valid_r <= 1'b0;
            if (st == IDLE) begin
                if (start) begin st <= LOW; half_r <= half_1; t <= half_1; n <= 6'd0; end
            end else if (!last) t <= t - 12'd1;
            else case (st)
                LOW: begin st <= HIGH; t <= half_r; end
                HIGH: begin
                    sh <= {sh[22:0], sd[1]};
                    n <= n + 6'd1;
                    if (n == 6'd23) begin st <= REST; t <= (gap == 12'd0) ? 12'd1 : gap; end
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
    reg [12:0] f_low;          // 这一段低电平几拍了
    reg [23:0] f_word;         // 从外面收：第一位放最高
    reg f_was;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin f_falls <= 0; f_low <= 0; f_word <= 0; f_was <= 1'b1; end
        else begin
            f_was <= sck;
            f_low <= sck ? 0 : f_low + 1;
            if (!busy && start) begin f_falls <= 0; f_word <= 0; end
            else begin
                if (!sck && f_was) f_falls <= f_falls + 1;
                if (st == HIGH && last) f_word[(24 - f_falls)] <= sd[1];
            end
        end
    wire [5:0] f_now = f_falls + (!sck && f_was);
    wire [23:0] f_gray = q ^ (q >> 1);
    always @(posedge clk) begin
        if (f_ok) begin
            p_clocks: assert (!valid || f_now == 24);
            p_low: assert (!(sck && $past(!sck)) || $past(f_low) + 1 == half_r);
            p_code: assert (!valid || q == f_word);
            p_keep: assert (valid || q == $past(q));
            c_done: cover (valid && q != 0);
        end
        if (rst_n) begin
            p_rest: assert (busy || sck);
            p_word: assert (!busy || (n < 24 ? (st != REST && (f_word >> (24 - n)) == (sh & ((33'd1 << n) - 1))) : (st == REST && sh == f_word)));
            p_time: assert (t != 0 && half_r != 0 && (st != LOW || (f_low + t == half_r && f_low < half_r && f_was == (f_low == 0)))
                && (st != HIGH || f_now == n + 1) && (st != LOW || f_now == n + 1)
                && (st != REST || f_now == 24) && (!valid || (st == IDLE && f_now == 24 && sh == f_word))
                && (n == 24 || (f_word & ((33'd1 << (24 - n)) - 1)) == 0 || !busy));
        end
    end
`ifdef GUIDE
    always @* begin assume (rst_n == f_past); assume (start); assume (half == 1); assume (gap == 1); assume (sdi); end
`endif
`endif
endmodule

// I²C 从机 I2C slave（address=34、data_bits=32）
module ssi_i2c_reader_i2c (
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
                            ADDR: if (sh[7:1] == 7'h22) then_ <= sh[0] ? RD : REG;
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
    wire f_me = f_live && f_cnt == 4'd8 && f_byte[7:1] == 7'h22;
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
    wire [0:53] f_say = {1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, f_rw, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b0, 1'b1};
    always @(posedge clk) f_t <= f_t + 1;
    always @* begin
        assume (rst_n == f_past);
        assume (scl == (f_t[1] || f_t < 8));
        assume (sda == (f_t < 6 ? 1'b1 : f_t < 8 ? 1'b0 : f_t < 224 ? f_say[(f_t - 8) >> 2] : 1'b1));
    end
`endif
`endif
endmodule

// 寄存器表 Register table（data_bits=32）
module ssi_i2c_reader_regs (
    input  wire         clk,  // 时钟 clock
    input  wire         rst_n,  // 复位，低有效 reset, active low
    input  wire [6:0]   raddr,  // 读哪个 Register to read
    output wire [31:0]  rdata,  // 它的值 Its value
    input  wire         we,  // 写 Write
    input  wire [6:0]   waddr,  // 写哪个 Register to write
    input  wire [31:0]  wdata,  // 写什么 What to write
    input  wire [23:0]  position_value  // 编码器最新读数 Latest encoder reading
);
    reg [31:0] rd;
    always @* case (raddr)
        7'h00: rd = {8'd0, position_value};
        default: rd = 32'd0;
    endcase
    assign rdata = rd;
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
            p_read: assert ((raddr != 7'd0 || rdata == {8'd0, position_value}));
            p_none: assert (raddr == 7'd0 || rdata == 32'd0);
        end
    end
`endif
endmodule

`default_nettype wire
