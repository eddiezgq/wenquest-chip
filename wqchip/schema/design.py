# -*- coding: utf-8 -*-
"""设计描述（design.yaml）：一颗芯片的规格、功能块、代码、实现四层。读进来就校验，错了说清楚在哪一行、怎么改。

格式说明见 docs/帮助/设计描述怎么写.md，决定见 ADR-0007 和 X1 细则。"""

import os
import re

import yaml

FORMATS = ("wqchip.design/0.1", "wqchip.design/0.2")  # 0.2 加了功能块的连线写法；0.1 照样能读
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
CORNER = re.compile(r"(nom|min|max)_(tt|ss|ff)_(\d{3}|n\d\d)C_\dv\d\d\Z")
WHAT_NAME = "名字只能用字母、数字、下划线，字母开头"
MIN_PERIOD_NS = 20.0  # V1 只做 50 MHz 以内（ADR-0005）
ACCESS = ("ro", "rw", "w1c", "const", "load", "pulse")
WIRE = re.compile(r"!?[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)?(\[\d+(:\d+)?\])?\Z")
ACCESS_SAYS = (
    "写 ro（只读）、rw（读写）、w1c（写 1 清除）、const（固定值）、load（值在别的块里，写入就装进去）"
    "或 pulse（写 1 出一个脉冲）"
)
WAIVABLE = ("T6",)  # 只有这一项可以由人放行（ADR-0007）


class DesignError(ValueError):
    """设计描述有错。problems 是一条条的说明"""

    def __init__(self, problems):
        self.problems = problems
        super().__init__("\n".join(problems))


class _Lines:
    """记住每个字段在第几行"""

    def __init__(self, text):
        self.at = {}
        root = yaml.compose(text, Loader=yaml.SafeLoader)
        if root is not None:
            self._walk(root, "")

    def _walk(self, node, path):
        self.at[path] = node.start_mark.line + 1
        if isinstance(node, yaml.MappingNode):
            seen = set()
            for k, v in node.value:
                p = path + "." + str(k.value) if path else str(k.value)
                if k.value in seen:
                    raise DesignError(["第 {} 行：{} 写了两次，留一个".format(k.start_mark.line + 1, p)])
                seen.add(k.value)
                self._walk(v, p)
                self.at[p] = k.start_mark.line + 1
        elif isinstance(node, yaml.SequenceNode):
            for i, v in enumerate(node.value):
                self._walk(v, "{}[{}]".format(path, i))

    def of(self, path):
        while path and path not in self.at:
            path = re.sub(r"(\.[^.\[\]]*|\[\d+\]|^[^.\[]*)\Z", "", path)
        return self.at.get(path, 1)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _name(v):
    return isinstance(v, str) and bool(IDENT.match(v))


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


class _Check:
    def __init__(self, lines):
        self.lines, self.problems = lines, []

    def bad(self, path, why):
        self.problems.append("第 {} 行 {}：{}".format(self.lines.of(path), path or "（整份）", why))

    def keys(self, d, path, must, may=()):
        """d 是字典、该有的都有、没有不认识的"""
        if not isinstance(d, dict):
            self.bad(path, "这里要写成“名字: 值”的几行")
            return False
        for k in must:
            if k not in d:
                self.bad(path, "少了 {}".format(k))
        for k in d:
            if k not in must and k not in may:
                self.bad("{}.{}".format(path, k) if path else str(k), "不认识这个字段，检查有没有拼错")
        return all(k in d for k in must)

    def that(self, ok, path, why):
        if not ok:
            self.bad(path, why)
        return bool(ok)

    def words(self, d, path):
        """中英文各一句"""
        if self.keys(d, path, ("zh", "en")):
            for k in ("zh", "en"):
                self.that(isinstance(d[k], str) and d[k].strip(), path + "." + k, "要写一句话")

    def items(self, v, path, empty=False):
        if not isinstance(v, list) or (not v and not empty):
            self.bad(path, "要是一个列表" + ("" if empty else "，至少一条"))
            return []
        return [(x, "{}[{}]".format(path, i)) for i, x in enumerate(v)]


def _bits(text):
    m = re.fullmatch(r"(\d+)(?::(\d+))?", str(text))
    if not m:
        return None
    hi, lo = int(m.group(1)), int(m.group(2) or m.group(1))
    return set(range(lo, hi + 1)) if 31 >= hi >= lo else None


def _wire(c, v, at):
    """一根线从哪来：引脚名、块名.端口、常数；前面加 ! 取反，后面 [3] 或 [7:0] 取几位；列表是拼起来，低位在前"""
    if isinstance(v, list):
        c.that(v, at, "列表里要有东西")
        for i, x in enumerate(v):
            c.that(not isinstance(x, list), at, "列表里不能再套列表")
            if not isinstance(x, list):
                _wire(c, x, "{}[{}]".format(at, i))
    elif _int(v):
        c.that(v >= 0, at, "常数不能是负的")
    else:
        c.that(isinstance(v, str) and WIRE.match(v), at, "写成 引脚名、块名.端口、块名.端口[7:0] 或常数")


def _spec(c, s):
    if not c.keys(s, "spec", ("purpose", "example_values", "clock", "reset", "supply_v", "pins"), ("registers",)):
        return
    c.words(s["purpose"], "spec.purpose")
    c.that(isinstance(s["example_values"], bool), "spec.example_values", "写 true 或 false")
    c.that(_num(s["supply_v"]) and s["supply_v"] > 0, "spec.supply_v", "要是大于 0 的数")
    pins = {}
    for p, at in c.items(s["pins"], "spec.pins"):
        if not c.keys(p, at, ("name", "dir", "zh", "en"), ("from",)):
            continue
        if "from" in p:
            c.that(p["dir"] == "out", at + ".from", "只有输出引脚才写从哪来")
            _wire(c, p["from"], at + ".from")
        if not c.that(_name(p["name"]), at + ".name", WHAT_NAME):
            continue
        c.that(p["name"] not in pins, at + ".name", "引脚 {} 写了两次".format(p["name"]))
        c.that(p["dir"] in ("in", "out"), at + ".dir", "写 in（输入）或 out（输出）")
        pins[p["name"]] = p["dir"]
    if c.keys(s["clock"], "spec.clock", ("port", "period_ns")):
        c.that(pins.get(str(s["clock"]["port"])) == "in", "spec.clock.port", "时钟要是引脚表里的一个输入")
        per = s["clock"]["period_ns"]
        c.that(_num(per) and per >= MIN_PERIOD_NS, "spec.clock.period_ns",
               "现在只做 50 MHz 以内，周期不能小于 {:g} ns".format(MIN_PERIOD_NS))  # fmt: skip
    if c.keys(s["reset"], "spec.reset", ("port", "active")):
        c.that(pins.get(str(s["reset"]["port"])) == "in", "spec.reset.port", "复位要是引脚表里的一个输入")
        c.that(s["reset"]["active"] in ("low", "high"), "spec.reset.active", "写 low 或 high")
    seen = {}
    for r, at in c.items(s.get("registers", []), "spec.registers", empty=True):
        if not c.keys(r, at, ("addr", "name", "access", "reset", "fields")):
            continue
        if c.that(_int(r["addr"]) and 0 <= r["addr"] <= 0x7F, at + ".addr", "地址要在 0x00–0x7F"):
            c.that(r["addr"] not in seen, at + ".addr", "地址和 {} 重了".format(seen.get(r["addr"])))
            seen[r["addr"]] = r["name"]
        c.that(_name(r["name"]), at + ".name", WHAT_NAME)
        c.that(r["access"] in ACCESS, at + ".access", ACCESS_SAYS)
        c.that(_int(r["reset"]) and 0 <= r["reset"] < 1 << 32, at + ".reset", "复位值要是 32 位以内的整数")
        used = set()
        for f, fa in c.items(r["fields"], at + ".fields"):
            if not c.keys(f, fa, ("bits", "zh", "en"), ("name", "access", "keep")):
                continue
            if "name" in f:
                c.that(_name(f["name"]), fa + ".name", WHAT_NAME)
            if "access" in f:
                c.that(f["access"] in ACCESS, fa + ".access", ACCESS_SAYS)
            if "keep" in f:
                c.that(f["keep"] in ("event", "clear"), fa + ".keep",
                       "同一拍又来事件又清除：写 event（留下事件）或 clear（清掉）")  # fmt: skip
            b = _bits(f["bits"])
            if c.that(b is not None, fa + ".bits", '写成 "7:4" 或 "0"，大的在前，0–31'):
                c.that(not used & b, fa + ".bits", "和上面的位重叠了")
                used |= b


def _code(c, d, blocks):
    if not c.keys(d, "code", ("source", "top", "files"), ("model", "sim", "gate_sim", "formal", "reference")):
        return
    if c.that(d["source"] in ("handwritten", "blocks"), "code.source", "写 handwritten（手写）或 blocks（功能块生成）"):
        c.that(d["source"] == "handwritten" or blocks, "code.source", "说是由功能块生成的，blocks 里却一块也没有")
        c.that(d["source"] == "blocks" or not blocks, "code.source", "blocks 里有块，代码就要由块生成，写 blocks")
    c.that(_name(d["top"]), "code.top", WHAT_NAME)
    paths = c.items(d["files"], "code.files") + [(d[k], "code." + k) for k in ("model", "sim", "gate_sim", "formal") if k in d]
    if "reference" in d and c.keys(d["reference"], "code.reference", ("file", "rename")):
        paths.append((d["reference"]["file"], "code.reference.file"))
        ren = d["reference"]["rename"]
        ok = isinstance(ren, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in ren.items())
        c.that(ok, "code.reference.rename", "写成“手写代码里的线名: 块名.线名”")
    for f, at in paths:
        ok = isinstance(f, str) and f and not os.path.isabs(f) and ".." not in re.split(r"[\\/]", f) and ":" not in f
        c.that(ok, at, "要写成相对 design.yaml 的路径，不能跑到外面去")


def _implementation(c, d):
    must = ("process", "library", "corners", "core_util_pct", "density_pct", "max_layer", "limits")
    if not c.keys(d, "implementation", must, ("flow", "reports", "waivers")):
        return
    for co, at in c.items(d["corners"], "implementation.corners"):
        c.that(isinstance(co, str) and CORNER.match(co), at, "工况名写成 nom_tt_025C_1v80 这样")
    for k in ("core_util_pct", "density_pct"):
        c.that(_num(d[k]) and 0 < d[k] < 100, "implementation." + k, "要在 0–100 之间")
    lim = ("max_transition_ns", "max_capacitance_pf", "max_fanout", "supply_drop_pct")
    if c.keys(d["limits"], "implementation.limits", lim):
        for k in lim:
            at = "implementation.limits." + k
            if c.keys(d["limits"][k], at, ("value", "source")):
                c.that(_num(d["limits"][k]["value"]) and d["limits"][k]["value"] > 0, at + ".value", "要是大于 0 的数")
                src = d["limits"][k]["source"]
                c.that(isinstance(src, str) and src.strip(), at + ".source", "写明出处；没有出处写“示例值”")
    if "flow" in d:
        c.that(isinstance(d["flow"], dict), "implementation.flow", "要写成“设置名: 值”")
    if "reports" in d:
        c.that(isinstance(d["reports"], str) and d["reports"] and not os.path.isabs(d["reports"])
               and ".." not in d["reports"], "implementation.reports", "要写成相对 design.yaml 的目录")  # fmt: skip
    for w, at in c.items(d.get("waivers", []), "implementation.waivers", empty=True):
        if c.keys(w, at, ("item", "nets", "reason", "by")):
            c.that(w["item"] in WAIVABLE, at + ".item", "只有 {} 可以放行".format("、".join(WAIVABLE)))
            c.items(w["nets"], at + ".nets")
            for k in ("reason", "by"):
                c.that(isinstance(w[k], str) and w[k].strip(), at + "." + k, "要写原因、写谁放行的")


def loads(text):
    try:
        lines = _Lines(text)
        d = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        raise DesignError(["第 {} 行：写法有错，多半是缩进或冒号".format(mark.line + 1 if mark else 1)]) from None
    c = _Check(lines)
    top = ("format", "name", "rev", "title", "notice", "spec", "blocks", "code", "implementation")
    if c.keys(d, "", top):
        c.that(d["format"] in FORMATS, "format", "这个版本只认 " + "、".join(FORMATS))
        c.that(_name(d["name"]), "name", WHAT_NAME)
        c.words(d["title"], "title")
        c.words(d["notice"], "notice")
        ids = set()
        for b, at in c.items(d["blocks"], "blocks", empty=True):
            if c.keys(b, at, ("id", "type"), ("params", "ports")):
                c.that(_name(b["type"]), at + ".type", WHAT_NAME)
                for k in ("params", "ports"):
                    c.that(isinstance(b.get(k, {}), dict), at + "." + k, "要写成“名字: 值”")
                if isinstance(b.get("ports"), dict):
                    for k, v in b["ports"].items():
                        _wire(c, v, "{}.ports.{}".format(at, k))
                if c.that(_name(b["id"]), at + ".id", WHAT_NAME):
                    c.that(b["id"] not in ids, at + ".id", "块名 {} 写了两次".format(b["id"]))
                    ids.add(b["id"])
        _spec(c, d["spec"])
        _code(c, d["code"], d["blocks"])
        c.that(not d["blocks"] or d["format"] != FORMATS[0], "format", "用功能块要写 " + FORMATS[1])
        _implementation(c, d["implementation"])
    if c.problems:
        raise DesignError(c.problems)
    return d


def load(path):
    """path 是 design.yaml 或它所在的目录"""
    if os.path.isdir(path):
        path = os.path.join(path, "design.yaml")
    with open(path, encoding="utf-8") as f:
        return loads(f.read())
