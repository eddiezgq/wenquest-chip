# -*- coding: utf-8 -*-
"""金属密度：用工艺库自带的 KLayout 规则量每层空着的比例 → density.json。量不出来就不写，判定会报“未知”。
用法：python3 density.py 版图.gds 顶层名 规则.lydrc 输出.json"""
import json
import os
import re
import subprocess
import sys
import tempfile


def main():
    gds, top, rule, out = sys.argv[1:]
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(["klayout", "-b", "-r", rule, "-rd", "input=" + os.path.abspath(gds), "-rd", "top_cell=" + top,
                            "-rd", "report=" + os.path.join(d, "r.lyrdb")], capture_output=True, text=True)
    text = r.stdout + r.stderr
    clear = {k: float(v) for k, v in re.findall(r"(\w+)_ca_density is ([\d.eE+-]+)", text)}
    if r.returncode or not clear:
        print("密度没量出来：", text[-1500:])
        return 1
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"rule": os.path.basename(rule), "clear_area": {k: round(v, 4) for k, v in clear.items()}}, f, indent=1)
    print(clear)
    return 0


if __name__ == "__main__":
    sys.exit(main())
