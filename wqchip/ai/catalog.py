# -*- coding: utf-8 -*-
"""给 AI 看的功能块目录：由块自己的说明和 guide.yaml 拼出来，数据，不联网、不调 AI。"""

import ast
import os

import yaml

from ..blocks import LIBRARY
from ..blocks.base import ones

HERE = os.path.dirname(os.path.abspath(__file__))
SPEEDS = {}


def guide():
    with open(os.path.join(HERE, "guide.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def sums(text, names):
    """guide.yaml 里自己写的小算式（位宽、默认值）"""
    if isinstance(text, (int, float)):
        return text

    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return names[n.id]
        a, b = go(n.left), go(n.right)
        return {"Add": lambda: a + b, "Sub": lambda: a - b, "Mult": lambda: a * b, "Div": lambda: a / b}[type(n.op).__name__]()

    return go(ast.parse(str(text), mode="eval"))


def usual(rule, port, width, clock_hz):
    """这个端口写常数时的默认值；没有就 None"""
    text = rule.get("const", {}).get(port)
    if text is None:
        return None
    return ones(width) if text == "full" else min(ones(width), round(sums(text, {"clk": clock_hz})))


def build(g=None):
    """→ 交给模型的目录"""
    g = g or guide()
    rows = []
    for name, cls in LIBRARY.items():
        r = g["blocks"][name]
        b = cls()
        params = []
        for k, d in cls.PARAMS.items():
            e = {"name": k, "what": d.zh, "allowed": list(d.choices) if d.choices else [d.lo, d.hi], "default": d.default}
            if k in r.get("must", ()):
                e["must_be_said"] = True
                e.pop("default")
            elif k in r.get("say", ()):
                e["needs_source"] = True
            params.append(e)
        ports = {"in": [], "out": []}
        if name != "regfile":
            for p in b.ports():
                e = {"name": p.name, "width": r["width"].get(p.name, 1), "what": p.zh}
                if p.dir == "in" and p.name in r.get("async", ()):
                    e["pin_ok"] = True
                if p.name in r.get("const", {}):
                    e["usual"] = r["const"][p.name]
                ports[p.dir].append(e)
        else:
            ports = {"in": [{"name": n, "width": r["width"].get(n, 1)} for n in ("raddr", "we", "waddr", "wdata")],
                     "out": [{"name": "rdata", "width": "data_bits"}]}  # fmt: skip
        rows.append({"type": name, "name": cls.TITLE[0], "about": cls.ABOUT[0], "use": r["use"], "params": params, **ports})
    return {
        "limits": "单时钟，不超过 50 MHz，几千门；没有模拟电路、存储器、处理器、双向引脚",
        "blocks": rows,
        "ask_keys": {r["key"]: r["zh"] for r in g["ask"]},
    }
