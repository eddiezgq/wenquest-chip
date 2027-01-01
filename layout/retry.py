# -*- coding: utf-8 -*-
"""这一次版图没收干净，下一次怎么改（ADR-0009）。只看结果、按固定规则改设置，限值一个不动。

用法：python3 retry.py 第几次 流程设置.json 运行目录 记录.json
退出码：0 干净了，不用再跑；10 设置已改好，再跑一次；11 没办法了，照现在的结果判"""

import collections
import glob
import json
import os
import re
import sys

MOST = 4
CELL = re.compile(r"sky130_fd_sc_hd__(\w+?_\d+)\s+(\\\S+ |\w+)\s*\(")
KEEP = re.compile(r"(inv|clkinv|buf|clkbuf|bufbuf|bufinv|dl|conb|tap|fill|decap|diode)")
ROW = re.compile(r"^(\S+)/(\w+)\s+([\d.]+)\s+([\d.]+)\s+-[\d.]+", re.M)
OUTPUTS = {"X", "Y", "Q", "Q_N", "COUT", "SUM"}


def drivers(netlist, reports):
    """各工况的超限清单 → {推线的单元: 几处}（同一处在几个工况里都超，只算一次）"""
    kind = {m.group(2).strip().lstrip("\\"): m.group(1) for m in CELL.finditer(netlist)}
    seen = set()
    for text in reports:
        part = text[text.find("max slew") :] if "max slew" in text else ""
        for stop in ("max fanout", "max cap"):
            k = part.find(stop)
            part = part[:k] if k > 0 else part
        for name, pin, *_ in ROW.findall(part):
            name = name.replace("\\", "")
            if pin in OUTPUTS and name in kind:
                seen.add((name, kind[name]))
    return collections.Counter(k for _, k in seen)


def following(config, crashed, found):
    """→ (新设置, 改了什么)；没有可改的就是 (None, 说明)"""
    c, pct = dict(config), config.get("DESIGN_REPAIR_MAX_SLEW_PCT", 20)
    if crashed:
        if pct <= 20:
            return None, "工具又崩了，修线余量已经降到 {}%".format(pct)
        c["DESIGN_REPAIR_MAX_SLEW_PCT"] = c["GRT_DESIGN_REPAIR_MAX_SLEW_PCT"] = 30 if pct > 30 else 20
        return c, "工具崩了：修线余量 {}% → {}%".format(pct, c["DESIGN_REPAIR_MAX_SLEW_PCT"])
    weak = sorted(k for k in found if not KEEP.match(k))
    cells = list(config.get("EXTRA_EXCLUDED_CELLS") or [])
    new = ["sky130_fd_sc_hd__" + k for k in weak if "sky130_fd_sc_hd__" + k not in cells]
    if new:
        c["EXTRA_EXCLUDED_CELLS"] = cells + new
        return c, "不用这几种单元：" + "、".join(k for k in weak if "sky130_fd_sc_hd__" + k in new)
    if found and pct in (20, 30, 40):
        c["DESIGN_REPAIR_MAX_SLEW_PCT"] = c["GRT_DESIGN_REPAIR_MAX_SLEW_PCT"] = pct + 5
        return c, "修线余量 {}% → {}%".format(pct, pct + 5)
    return None, "没有可以改的了"


def main():
    n, path, run, log = int(sys.argv[1]), *sys.argv[2:]
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    rows = []
    if os.path.exists(log):
        with open(log, encoding="utf-8") as f:
            rows = json.load(f)
    nets = glob.glob(os.path.join(run, "final", "nl", "*.nl.v"))
    texts = []
    for p in glob.glob(os.path.join(run, "*-openroad-stapostpnr", "*", "checks.rpt")):
        with open(p, encoding="utf-8", errors="replace") as f:
            texts.append(f.read())
    # 工具崩了也会留半截网表：版图文件和各工况的报告都在，才算走完
    done = bool(nets and texts and glob.glob(os.path.join(run, "final", "gds", "*.gds")))
    found = collections.Counter()
    if done:
        with open(nets[0], encoding="utf-8") as f:
            found = drivers(f.read(), texts)
    row = {"n": n, "finished": done, "slow": dict(sorted(found.items()))}
    if done and not found:
        code, row["next"] = 0, None
    elif n >= MOST:
        code, row["next"] = 11, None
    else:
        new, row["next"] = following(config, not done, found)
        code = 10 if new else 11
        if new:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(new, f, indent=2)
    with open(log, "w", encoding="utf-8") as f:
        json.dump(rows + [row], f, ensure_ascii=False, indent=1)
    print("第 {} 次：{}；{}".format(n, "走完了" if done else "工具中途停了", "翻转太慢 {} 处".format(sum(found.values())) if found else "没有超限" if done else "不知道有没有超限"),
          "→ " + row["next"] if row["next"] else "")  # fmt: skip
    return code


if __name__ == "__main__":
    sys.exit(main())
