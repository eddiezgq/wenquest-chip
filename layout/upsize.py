# -*- coding: utf-8 -*-
"""综合完、布局前：把带负载多的弱单元换大一号，逻辑不变；并给它们打上记号，免得工具后来又换小（工具修线时不看最慢工况，真换小过，X4 细则施工记录）。
为什么要这一步：慢工况（1.60 V、100 ℃）下，管子串联的门（或非、复合门）用最小号带两三个负载，信号翻转就超过 0.75 ns；
版图工具只会加缓冲器、不会换大，加了也没用；整类禁用又会让它崩（X2 细则第九节）。

用法：python3 upsize.py 门级网表.v 单元库.v（就地改）"""
import collections
import re
import sys

CELL = re.compile(r"^(\s*)(sky130_fd_sc_hd__(\w+?)_(\d+))(\s+(?:\\\S+ |\w+)\s*\()(.*?)(\);)", re.M | re.S)
PIN = re.compile(r"\.(\w+)\(\s*(.*?)\s*\)", re.S)
OUTPUTS = {"X", "Y", "Q", "Q_N", "COUT", "SUM", "HI", "LO"}
# 单元 → 每一号最多带几个输入：（最小号，2 号，4 号）
STACKED = re.compile(r"(nor[234]b*|nand[34]b*|a\w+oi|o\w+ai|xn?or[23])$")
KEEP = re.compile(r"(inv|clkinv|buf|clkbuf|dl|conb|tap|fill|decap|diode)")  # 这些不归这里管
HEAVY = re.compile(r"(nor[34]b*|a[23]\d1oi|a2\d2oi|a31oi|o31ai)$")  # 三个以上串联：最小号带一个都勉强
MARK = "wqk"  # 换过的、管子串联的单元名字前面加上它；流程设置 RSZ_DONT_TOUCH_RX 认这个记号，工具就不许再动
LIMIT = {"heavy": (0, 1, 8), "stacked": (1, 2, 8), "other": (5, 10, 20)}


def sizes(library):
    have = collections.defaultdict(set)
    for base, n in re.findall(r"^\s*module\s+sky130_fd_sc_hd__(\w+?)_(\d+)\b", library, re.M):
        have[base].add(int(n))
    return have


def wanted(base, loads, have):
    """→ 该用几号；库里没有正好的就取再大一号，再没有就取最大的"""
    small, two, four = LIMIT["heavy" if HEAVY.match(base) else "stacked" if STACKED.match(base) else "other"]
    need = 1 if loads <= small else 2 if loads <= two else 4
    fit = sorted(n for n in have if n >= need)
    return fit[0] if fit else max(have)


def mark(name):
    """“  _12_ (” → “  wqk_12_ (”；带反斜杠的名字记号加在反斜杠后面"""
    return re.sub(r"^(\s+\\?)", lambda m: m.group(1) + MARK, name, count=1)


def upsize(netlist, library):
    """→ (新网表, {原来的单元 → 换成的: 个数})"""
    have, loads = sizes(library), collections.Counter()
    for m in CELL.finditer(netlist):
        for pin, net in PIN.findall(m.group(6)):
            if pin not in OUTPUTS:
                loads[net] += 1
    done = collections.Counter()

    def swap(m):
        base, now = m.group(3), int(m.group(4))
        if base not in have or KEEP.match(base):
            return m.group(0)
        n = max([loads[net] for pin, net in PIN.findall(m.group(6)) if pin in OUTPUTS] or [0])
        new = max(now, wanted(base, n, have[base]))
        if new != now:
            done["{}_{} → {}".format(base, now, new)] += 1
        elif new < 2 and not STACKED.match(base):
            return m.group(0)
        return m.group(1) + "sky130_fd_sc_hd__{}_{}".format(base, new) + mark(m.group(5)) + m.group(6) + m.group(7)

    return CELL.sub(swap, netlist), done


def main():
    path, lib = sys.argv[1:]
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(lib, encoding="utf-8", errors="replace") as f:
        new, done = upsize(text, f.read())
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    print("换大 {} 个：{}".format(sum(done.values()), "，".join("{} {} 个".format(k, n) for k, n in done.most_common())))


if __name__ == "__main__":
    main()
