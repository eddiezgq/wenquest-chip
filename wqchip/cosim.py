# -*- coding: utf-8 -*-
"""逐拍仿真：同一串激励，Icarus Verilog 跑代码、Python 跑参考模型，每拍比全部输出。"""

import os
import subprocess
import tempfile

from . import tools


def bench(top, ins, outs, clk="clk"):
    """测试平台。ins、outs：[(端口, 位宽)]，rst_n 算输入。时钟沿之前采样输出"""
    wi, wo = sum(w for _, w in ins), sum(w for _, w in outs)
    t = ["`timescale 1ns/1ps", "module tb;", "    reg clk = 0;", "    reg [{}:0] w;".format(wi - 1), "    wire [{}:0] o;".format(wo - 1),
         "    reg [{}:0] mem [0:1048575];".format(wi - 1), "    integer n, i, f;", "    {} dut (.{}(clk)".format(top, clk)]  # fmt: skip
    for vec, group in (("w", ins), ("o", outs)):
        at = 0
        for name, width in group:
            t[-1] += ",\n        .{}({}[{}:{}])".format(name, vec, at + width - 1, at)
            at += width
    t[-1] += ");"
    t.append("""    initial begin
        if (!$value$plusargs("n=%d", n)) n = 0;
        $readmemh("stim.hex", mem, 0, n - 1);
        f = $fopen("trace.txt", "w");
        for (i = 0; i < n; i = i + 1) begin
            w = mem[i];
            #9 $fdisplay(f, "%h", o);
            #1 clk = 1;
            #10 clk = 0;
        end
        $fclose(f);
        $finish;
    end
endmodule""")
    return "\n".join(t) + "\n"


def run(verilog, top, ins, outs, words, extra=(), limit=300, clk="clk"):
    """→ 每拍 {输出: 值}；有不定值的输出给 None。extra：另外要一起编译的文件、开关"""
    if len(words) > 1 << 20:
        raise ValueError("激励太长")
    with tempfile.TemporaryDirectory(prefix="wqchip-sim-") as d:
        for name, text in (("dut.v", verilog), ("tb.v", bench(top, ins, outs, clk))):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        with open(os.path.join(d, "stim.hex"), "w", encoding="utf-8") as f:
            for w in words:
                v = at = 0
                for name, width in ins:
                    v |= w[name] << at
                    at += width
                f.write("{:x}\n".format(v))
        for cmd in ([tools.find("iverilog"), "-g2012", "-o", "tb.vvp", "-s", "tb", *extra, "tb.v", "dut.v"],
                    [tools.find("vvp"), "-n", "tb.vvp", "+n={}".format(len(words))]):  # fmt: skip
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit)
            if r.returncode:
                raise RuntimeError("仿真没跑成：" + (r.stderr or r.stdout).strip()[-800:])
        with open(os.path.join(d, "trace.txt"), encoding="utf-8") as f:
            lines = f.read().split()
    res = []
    total = sum(w for _, w in outs)
    for ln in lines:
        row, at = {}, 0
        bits = "".join("{:04b}".format(int(c, 16)) if c in "0123456789abcdef" else "xxxx" for c in ln.lower())[-total:]
        for name, width in outs:
            part = bits[total - at - width : total - at]
            row[name] = None if "x" in part else int(part, 2)
            at += width
        res.append(row)
    return res


def differences(got, want):
    """→ [(拍, 输出, 代码给的, 模型给的)]"""
    bad = [(k, n, g.get(n), w[n]) for k, (g, w) in enumerate(zip(got, want, strict=False)) for n in w if g.get(n) != w[n]]
    if len(got) != len(want):
        bad.append((min(len(got), len(want)), "拍数", len(got), len(want)))
    return bad


def block(b, words, verilog=None):
    """一块：代码和参考模型逐拍比 → 不同的地方"""
    ins = [("rst_n", 1)] + [(p.name, p.width) for p in b.inputs()]
    outs = [(p.name, p.width) for p in b.outputs()]
    return differences(run(verilog or b.verilog("m"), "m", ins, outs, words), b.model_run(words))
