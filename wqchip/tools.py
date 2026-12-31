# -*- coding: utf-8 -*-
"""找本机的芯片工具。都是独立程序，用命令行调（ADR-0003）；找不到就说缺哪个，不假装跑过。"""

import importlib.util
import os
import shutil
import site
import subprocess
import sys

NAMES = {
    "yosys": ("yosys", "yowasp-yosys"),  # 综合。后一个是能 pip 装的版本，Windows 上也能用
    "iverilog": ("iverilog",),  # 逐拍仿真：编译
    "smtbmc": ("yosys-smtbmc", "yowasp-yosys-smtbmc"),  # 形式验证：把电路和性质交给求解器
    "z3": ("z3",),  # 求解器（pip 的 z3-solver 自带）
    "vvp": ("vvp",),  # 逐拍仿真：运行
}


# 安装包里没有 pip 生成的启动程序（里面写死了路径，搬不动），直接用自带的 Python 跑这几个函数
MODULE = {"yosys": "_run_yosys_argv", "smtbmc": "_run_yosys_smtbmc_argv"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Missing(RuntimeError):
    """缺工具"""


def _path():
    """系统的搜索路径，再加上 Python 自己放程序的几处：Windows 上 pip 把 z3.exe 放在 bin 里，那里默认搜不到"""
    own = [os.path.join(base, d) for base in (sys.prefix, site.getuserbase()) for d in ("bin", "Scripts")]
    own.append(os.path.join(ROOT, "lib", "bin"))  # 安装包里的 z3.exe
    return os.pathsep.join([os.environ.get("PATH", "")] + own)


def env():
    """给子程序的环境：它们自己再去找 z3 时也找得到"""
    return dict(os.environ, PATH=_path())


def find(name):
    for exe in NAMES[name]:
        path = shutil.which(exe, path=_path())
        if path:
            return path
    raise Missing("没找到 {}（试过 {}）".format(name, "、".join(NAMES[name])))


def cmd(name):
    """→ 命令行开头那一段（列表），后面接参数"""
    try:
        return [find(name)]
    except Missing:
        if name in MODULE and importlib.util.find_spec("yowasp_yosys"):
            exe = sys.executable
            if os.path.basename(exe).lower() == "pythonw.exe":  # 窗口版的没有输出
                exe = os.path.join(os.path.dirname(exe), "python.exe")
            return [exe, "-c", "import yowasp_yosys as y; y.{}()".format(MODULE[name])]
        raise


def have(name):
    try:
        return bool(cmd(name))
    except Missing:
        return False


def version(name):
    """第一行版本说明"""
    r = subprocess.run([*cmd(name), "-V"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (r.stdout or r.stderr).strip().split("\n")[0]
