# -*- coding: utf-8 -*-
"""找本机的芯片工具。都是独立程序，用命令行调（ADR-0003）；找不到就说缺哪个，不假装跑过。"""

import shutil
import subprocess

NAMES = {
    "yosys": ("yosys", "yowasp-yosys"),  # 综合。后一个是能 pip 装的版本，Windows 上也能用
    "iverilog": ("iverilog",),  # 逐拍仿真：编译
    "smtbmc": ("yosys-smtbmc", "yowasp-yosys-smtbmc"),  # 形式验证：把电路和性质交给求解器
    "z3": ("z3",),  # 求解器（pip 的 z3-solver 自带）
    "vvp": ("vvp",),  # 逐拍仿真：运行
}


class Missing(RuntimeError):
    """缺工具"""


def find(name):
    for exe in NAMES[name]:
        path = shutil.which(exe)
        if path:
            return path
    raise Missing("没找到 {}（试过 {}）".format(name, "、".join(NAMES[name])))


def have(name):
    try:
        return bool(find(name))
    except Missing:
        return False


def version(name):
    """第一行版本说明"""
    r = subprocess.run([find(name), "-V"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (r.stdout or r.stderr).strip().split("\n")[0]
