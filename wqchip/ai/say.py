# -*- coding: utf-8 -*-
"""只看需求原文就能判的事：说没说过某件事、是不是明摆着做不了、数字有没有出处。纯函数，不调 AI、不联网。"""

import ast
import math
import re
import unicodedata

CN = {c: i for i, c in enumerate("零一二三四五六七八九")}
CN["两"] = 2
UNIT = {"十": 10, "百": 100, "千": 1000, "万": 10000}
EN = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
EN.update(single=1, dual=2, double=2, triple=3)


def plain(text):
    """去掉空白，全角变半角，小写：抄原话时空格不一样不算抄错"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text))).lower()


def quoted(quote, requirement):
    q = plain(quote)
    return bool(q) and q in plain(requirement)


def _cn(s):
    total = part = 0
    for c in s:
        if c in CN:
            part = CN[c]
        else:
            u = UNIT[c]
            if u == 10000:
                total, part = (total + part) * u or u, 0
            else:
                total, part = total + (part or 1) * u, 0
    return total + part


def numbers(text):
    """原话里的数：0x40、115200、1,000、0.5、1 万、二十四、two"""
    t = unicodedata.normalize("NFKC", str(text)).lower()
    out = {float(int(m, 16)) for m in re.findall(r"0x([0-9a-f]+)", t)}
    t = re.sub(r"0x[0-9a-f]+", " ", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*([万千百]?)", t):
        out.add(float(m[1]) * UNIT.get(m[2], 1))
        out.add(float(m[1]))
    out |= {float(_cn(m)) for m in re.findall(r"[零一二两三四五六七八九十百千万]+", t)}
    out |= {float(EN[w]) for w in re.findall(r"[a-z]+", t) if w in EN}
    return out


def _digits(x):
    """有效数字，不管小数点在哪：10 毫秒和 0.01 秒是同一个数换单位"""
    if x == 0:
        return 0.0
    return round(abs(x) / 10 ** math.floor(math.log10(abs(x)) + 1e-12), 6)


def worked(how, quote, clock_hz):
    """按算式算。算式里的数只能来自原话（可以挪小数点换单位）、时钟 clk、或者 1、2。→ (结果, 错在哪)"""
    try:
        tree = ast.parse(str(how), mode="eval")
    except SyntaxError:
        return None, "算式写得不对"
    known = {_digits(n) for n in numbers(quote)} | {_digits(1), _digits(2)}

    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            if _digits(n.value) not in known:
                raise ValueError("算式里的 {} 在引用的原话里找不到".format(n.value))
            return float(n.value)
        if isinstance(n, ast.Name) and n.id == "clk":
            return float(clock_hz)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -go(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
            a, b = go(n.left), go(n.right)
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b}[type(n.op)] if not isinstance(n.op, ast.Div) else a / b
        raise ValueError("算式只能用加减乘除、数字和 clk")

    try:
        return go(tree), None
    except (ValueError, ZeroDivisionError, OverflowError) as e:
        return None, str(e)


def near(value, exact):
    """取整以后就是它"""
    return exact is not None and value in (math.floor(exact + 1e-9), math.ceil(exact - 1e-9))


def unsaid(requirement, rules, types=()):
    """该说没说的：→ [规矩]。types：单子里用了哪些块"""
    t = unicodedata.normalize("NFKC", requirement)
    out = []
    for r in rules:
        asked = ("if_text" in r and re.search(r["if_text"], t, re.I)) or set(r.get("if_block", ())) & set(types)
        if asked and not re.search(r["said"], requirement, re.I) and not re.search(r["said"], t, re.I):
            out.append(r)
    return out


def beyond(requirement, guide):
    """明摆着做不了的 → [{what, quote}]"""
    t = unicodedata.normalize("NFKC", requirement)
    out = []
    for r in guide["cannot"]:
        if "mhz" in r:
            hits = [m for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(mhz|ghz)", t, re.I)
                    if float(m[1]) * (1000 if m[2].lower() == "ghz" else 1) > r["mhz"]]  # fmt: skip
        else:
            hits = list(re.finditer(r["text"], t, re.I))
        hits = [m for m in hits if not re.search(guide["negated"], t[: m.start()], re.I)]
        if hits:
            out.append({"what": r["what"], "quote": hits[0][0]})
    return out


def clauses(requirement):
    """按标点和“和、and”切成小句 → [(起, 止)]，位置是在 plain() 以后的文字里"""
    t = unicodedata.normalize("NFKC", requirement).lower()
    parts = re.split(r"[,;:!?，。；：、！？\n()]|\.(?=\s|$)|\band\b", t)
    whole, out, at = plain(requirement), [], 0
    for p in parts:
        p = plain(p)
        if len(p) >= 2:
            k = whole.find(p, at)
            if k >= 0:
                out.append((k, k + len(p)))
                at = k + len(p)
    return out


def uncovered(requirement, quotes):
    """哪几小句谁也没提到 → [小句]"""
    whole, seen = plain(requirement), set()
    for q in quotes:
        q = plain(q)
        k = whole.find(q) if q else -1
        while k >= 0:
            seen |= set(range(k, k + len(q)))
            k = whole.find(q, k + 1)
    return [whole[a:b] for a, b in clauses(requirement) if len(seen & set(range(a, b))) < min(2, b - a)]
