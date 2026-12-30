// 门级仿真的测试平台：只看引脚（门级网表里没有 cnt、idx 这些名字）。每拍末尾写出 MISO，由 gate.py 和参考模型逐拍比。
`timescale 1ns/1ps
module tb_gate;
    reg clk = 0;
    reg [6:0] w;
    reg [6:0] mem [0:200000];
    integer n, i, f;
    wire miso;
    wq_encif dut (.clk(clk), .rst_n(w[6]), .enc_a(w[0]), .enc_b(w[1]), .enc_z(w[2]),
                  .sclk(w[3]), .cs_n(w[4]), .mosi(w[5]), .miso(miso));
    initial begin
        if (!$value$plusargs("n=%d", n)) n = 0;
        $readmemh("stim.hex", mem);
        f = $fopen("trace.txt", "w");
        for (i = 0; i < n; i = i + 1) begin
            w = mem[i];
            #10 clk = 1;
            #10 $fdisplay(f, "%b", miso);
            clk = 0;
        end
        $fclose(f);
        $finish;
    end
endmodule
