# -*- coding: utf-8 -*-
"""门级仿真：布线后的网表加工艺库的单元模型，跑同样九组激励，MISO 和参考模型逐拍比。寄存器的值都由 SPI 读回，所以引脚一致就够。
用法：python3 gate.py --netlist 网表.v --cells 单元库目录 --out 结果目录 [--allow-fail]"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "model"))
import encif as E  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--cells", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cells = [os.path.join(a.cells, n) for n in ("primitives.v", "sky130_fd_sc_hd.v")]
    res = {"cases": []}
    with tempfile.TemporaryDirectory(prefix="encif-gate-") as tmp:
        vvp = os.path.join(tmp, "tb.vvp")
        subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0.01", "-o", vvp, "-s", "tb_gate",
                        os.path.join(HERE, "tb_gate.v"), a.netlist] + cells, check=True)
        for name, st in E.cases().items():
            with open(os.path.join(tmp, "stim.hex"), "w") as f:
                f.write("\n".join("{:02x}".format(x) for x in st.w) + "\n")
            subprocess.run(["vvp", "-n", vvp, "+n={}".format(len(st.w))], cwd=tmp, check=True, capture_output=True)
            with open(os.path.join(tmp, "trace.txt")) as f:
                got = f.read().split()
            want = [str(int(x[3])) for x in E.run(st.w)]
            bad = [k for k in range(len(want)) if k >= len(got) or got[k] != want[k]]
            res["cases"].append({"name": name, "cycles": len(want), "mismatches": len(bad), "first_mismatch": bad[0] if bad else None})
            print(name, len(want), "拍，不同", len(bad))
    res["pass"] = all(c["mismatches"] == 0 for c in res["cases"])
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
