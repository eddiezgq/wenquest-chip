# -*- coding: utf-8 -*-
"""核对 AI 交的单子（X3 细则 D1–D5）→ 做不了、要问人、有毛病要改，或者一份能往下走的设计描述。纯代码，不调 AI。

单子的样子见 models.SCHEMA。AI 的数只有通过核对才进设计；引用的原话要真在需求里。"""

import os
import re

import yaml

from ..blocks.base import ones
from ..chip import Chip
from ..checks import wiring
from ..schema import design as D
from . import catalog, say

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
NOTICE = {"zh": "AI 起草，未经硅验证，未流片；等人确认", "en": "Drafted by AI: not proven in silicon, not taped out, waiting for a person to confirm"}
CLOCK_MHZ = 50


def _list(v):
    return v if isinstance(v, list) else []


def _dicts(v):
    return [x for x in _list(v) if isinstance(x, dict)]


def compose(ans, process="sky130A"):
    """单子 → 设计描述。时钟、复位、实现层由程序补，AI 不管"""
    with open(os.path.join(DATA, process + ".yaml"), encoding="utf-8") as f:
        p = yaml.safe_load(f)
    name = ans.get("name")
    mhz = ans.get("clock_mhz") or CLOCK_MHZ
    said = "SKY130 工艺库给 LibreLane 的默认值"
    pins = [{"name": "clk", "dir": "in", "zh": "时钟 {:g} MHz".format(mhz) if isinstance(mhz, (int, float)) else "时钟", "en": "Clock"},
            {"name": "rst_n", "dir": "in", "zh": "复位，低有效", "en": "Reset, active low"}]  # fmt: skip
    spec = {
        "purpose": ans.get("purpose"),
        "example_values": True,
        "clock": {"port": "clk", "period_ns": round(1000 / mhz, 6) if isinstance(mhz, (int, float)) and mhz > 0 else mhz},
        "reset": {"port": "rst_n", "active": "low"},
        "supply_v": 1.8,
        "pins": pins + _list(ans.get("pins")),
    }
    if _list(ans.get("registers")):
        spec["registers"] = ans["registers"]
    return {
        "format": D.FORMATS[-1],
        "name": name,
        "rev": "草稿",
        "title": ans.get("title"),
        "notice": dict(NOTICE),
        "spec": spec,
        "blocks": _list(ans.get("blocks")),
        "code": {"source": "blocks", "top": name, "files": ["rtl/{}.v".format(name)], "sim": "out/sim/summary.json",
                 "gate_sim": "out/gate/summary.json", "formal": "out/formal/summary.json"},
        "implementation": {
            "process": process, "library": p["library"], "corners": list(p["corners"]), "core_util_pct": 40, "density_pct": 55, "max_layer": "met4",
            "limits": {"max_transition_ns": {"value": p["max_transition_ns"], "source": said},
                       "max_capacitance_pf": {"value": p["max_capacitance_pf"], "source": said},
                       "max_fanout": {"value": p["max_fanout"], "source": said}, "supply_drop_pct": {"value": 5, "source": "示例值"}},
            "reports": "out/layout",
        },
    }  # fmt: skip


def to_yaml(doc):
    head = "# AI 起草、程序核对过的设计描述，等人确认。每个数从哪来见确认页。示例设计，未流片，未经硅验证。\n"
    return head + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=160)


class Sources:
    """每个数的出处"""

    def __init__(self, rows, requirement, clock_hz, words):
        self.req, self.clk, self.words = requirement, clock_hz, words
        self.rows = {str(r.get("at")): r for r in _dicts(rows)}
        self.used, self.table, self.bad = set(), [], []

    def note(self, at, value, how, detail, what):
        """what：(中, 英)，这个数是什么"""
        self.table.append({"at": at, "value": value, "from": how, "detail": detail, "what": {"zh": what[0], "en": what[1]}})

    def check(self, at, value, usual, what):
        """一个数站不站得住。usual：库里的默认值，没有就 None"""
        r = self.rows.get(at)
        if r is None:
            if usual is not None and value == usual:
                self.note(at, value, "default", "需求没说，用库里的默认值", what)
            else:
                self.bad.append("{} = {}（{}）没有出处：需求里说过就引原话；没说过就用默认值{}".format(
                    at, value, what[0], "" if usual is None else " {}".format(usual)))  # fmt: skip
            return
        self.used.add(at)
        quote = r.get("quote")
        if not say.quoted(quote, self.req):
            self.bad.append("{} 引用的“{}”在需求里找不到，要原样抄".format(at, quote))
            return
        if isinstance(value, str):
            pat = self.words.get(at.split(".")[-1], {}).get(value)
            if not pat or not re.search(pat, quote, re.I):
                self.bad.append("{} = {}：引用的“{}”里没说这个".format(at, value, quote))
                return
            self.note(at, value, "said", quote, what)
        elif r.get("how"):
            got, why = say.worked(r["how"], quote, self.clk)
            if why or not say.near(value, got):
                self.bad.append("{} = {}：按“{}”算出来是 {}".format(at, value, r["how"], why or "{:g}".format(got)))
                return
            self.note(at, value, "worked", "{}（{}）".format(r["how"], quote), what)
        elif float(value) in say.numbers(quote):
            self.note(at, value, "said", quote, what)
        else:
            self.bad.append("{} = {}：引用的“{}”里没有这个数；由它算出来的，写上算式 how".format(at, value, quote))


def _about(b, x):
    return "{}：{}".format(b.TITLE[0], x.zh), "{}: {}".format(b.TITLE[1], x.en)


def _field(ans, name, lang):
    """寄存器字段的说明"""
    for r in _dicts(ans.get("registers")):
        for f in _dicts(r.get("fields")):
            if "{}_{}".format(r.get("name"), f.get("name")).lower() == name:
                return "{} {}".format(r["name"], f[lang])
    return name


def _provenance(chip, ans, src, g):
    """参数、写成常数的端口、寄存器复位值，一个个查出处"""
    given = {b["id"]: b.get("params") or {} for b in chip.d["blocks"]}
    for k, b in chip.blocks.items():
        r = g["blocks"][b.TYPE]
        for p in r.get("say", ()):
            if b.TYPE == "clk_reset" and k + ".tick" in chip.unused:
                continue
            usual = None if p in r.get("must", ()) else type(b).PARAMS[p].default
            if p in given[k] or usual is None:
                src.check("{}.{}".format(k, p), b.p[p], usual, _about(b, type(b).PARAMS[p]))
            else:
                src.note("{}.{}".format(k, p), b.p[p], "default", "需求没说，用库里的默认值", _about(b, type(b).PARAMS[p]))
        for p in b.inputs():
            wires = chip.conn[k, p.name]
            if len(wires) != 1 or wires[0].src is not None or p.width == 1:
                continue
            v = wires[0].value
            if v == 0 and p.name in r.get("tie0", ()):
                continue
            src.check("{}.{}".format(k, p.name), v, catalog.usual(r, p.name, p.width, src.clk), _about(b, p))
    feeds = {}
    for (k, p), wires in chip.conn.items():
        for w in wires:
            if w.src:
                feeds.setdefault(w.src, []).append((k, p, sum(x.width for x in wires)))
    for k, b in chip.blocks.items():
        for f in getattr(b, "fields", ()):
            if f.access == "rw" and f.reset and f.width > 1:
                usual = [catalog.usual(g["blocks"][chip.blocks[x].TYPE], p, w, src.clk) for x, p, w in feeds.get(k + "." + f.name, ())]
                usual = next((u for u in usual if u is not None), None)
                if usual is None and f.reset == ones(f.width):
                    usual = f.reset
                src.check(f.name, f.reset, usual, (_field(ans, f.name, "zh") + "，复位以后的值", _field(ans, f.name, "en") + ", value after reset"))


def _rounds(problems):
    return [re.sub(r"^第 \d+ 行 ?", "", p) for p in problems]


def check(ans, requirement, g=None):
    """核对一张单子。模型什么都可能写：写得不成样子就退回去，不能让程序崩"""
    try:
        return _check(ans, requirement, g or catalog.guide())
    except (TypeError, KeyError, ValueError, AttributeError, IndexError, OverflowError) as e:
        why = "单子的写法不对，照例子的样子写：{} {}".format(type(e).__name__, e)
        return {"status": "fix", "cannot": [], "asks": [], "problems": [why], "design": None, "chip": None, "sources": []}


def _check(ans, requirement, g):
    """→ {status: cannot|ask|fix|ok, cannot, asks, problems, design, chip, sources}"""
    rep = {"status": "fix", "cannot": [], "asks": [], "problems": [], "design": None, "chip": None, "sources": []}
    if not isinstance(ans, dict):
        rep["problems"] = ["没有交单子，或者没写完"]
        return rep
    blocks = _dicts(ans.get("blocks"))
    types = [b["type"] for b in blocks if isinstance(b.get("type"), str)]
    # 一、做不了的：AI 说的要引原话；程序自己也看一遍，AI 没说也算
    outside = [x.get("quote") for x in _dicts(ans.get("outside")) if say.quoted(x.get("quote"), requirement)]
    plain = [x for x in say.beyond(requirement, g) if not any(say.quoted(x["quote"], q) for q in outside)]
    told = [x for x in _dicts(ans.get("cannot")) if x.get("what")]
    wrong = [x for x in told if not say.quoted(x.get("quote"), requirement)]
    if plain or (told and not wrong):
        rep["status"] = "cannot"
        rep["cannot"] = plain + [{"what": {"zh": x["what"], "en": x["what"]}, "quote": x["quote"]} for x in told if x not in wrong]
        return rep
    # 二、要问人的：该说没说的由程序定；AI 另外发现两句对不上的，也问
    asks = [{"key": r["key"], "zh": r["zh"], "en": r["en"]} for r in say.unsaid(requirement, g["ask"], types)]
    needless = []
    for x in _dicts(ans.get("asks")):
        q = [y for y in _list(x.get("quotes")) if say.quoted(y, requirement)]
        if x.get("key") == "conflict" and len({say.plain(y) for y in q}) >= 2 and x.get("question"):
            asks.append({"key": "conflict", "zh": x["question"], "en": x["question"], "quotes": q})
        elif x.get("key") not in [a["key"] for a in asks]:
            needless.append(x)
    if asks:
        rep.update(status="ask", asks=asks)
        return rep
    bad = rep["problems"]
    bad += ["说做不了，可是引用的“{}”在需求里找不到".format(x.get("quote")) for x in wrong]
    bad += ["“{}”不用问人：需求里说了，或者有默认值，用默认值就行".format(x.get("question") or x.get("key")) for x in needless]
    if not blocks:
        bad.append("没有放任何功能块")
        return rep
    # 三、格式和连线
    try:
        doc = D.loads(to_yaml(compose(ans)))
        chip = Chip(doc)
        chip.verilog()
    except D.DesignError as e:
        bad += _rounds(e.problems)
        return rep
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        bad.append("单子的写法不对：{}".format(e))
        return rep
    bad += wiring.run(chip, g)
    # 四、数字的出处
    mhz = 1000 / doc["spec"]["clock"]["period_ns"]
    src = Sources(ans.get("sources"), requirement, mhz * 1e6, g["words"])
    src.check("clock", int(mhz) if mhz == int(mhz) else mhz, CLOCK_MHZ, ("时钟，MHz", "Clock, MHz"))
    _provenance(chip, ans, src, g)
    bad += src.bad
    # 五、需求有没有漏：每一小句都要有人认领，认领的要指到真东西上
    names = set(chip.blocks) | {p["name"] for p in doc["spec"]["pins"]} | {r["name"] for r in doc["spec"].get("registers", [])}
    quotes = []
    for x in _dicts(ans.get("demands")):
        where = set(re.findall(r"[A-Za-z]\w*", str(x.get("where"))))
        if not say.quoted(x.get("quote"), requirement):
            bad.append("需求清单里引用的“{}”在需求里找不到".format(x.get("quote")))
        elif not where & names:
            bad.append("“{}”写的去处 {} 不是引脚、寄存器或块的名字".format(x["quote"], x.get("where")))
        else:
            quotes.append(x["quote"])
    bad += ["需求里的“{}”没有着落：在 demands 里写明由谁来做".format(c) for c in say.uncovered(requirement, quotes + outside)]
    rep.update(design=doc, chip=chip, sources=src.table)
    if not bad:
        rep["status"] = "ok"
    return rep


