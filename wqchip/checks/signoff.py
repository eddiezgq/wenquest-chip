# -*- coding: utf-8 -*-
"""签核判定：一颗芯片能不能流片。纯函数：不读文件、不联网、不调 AI、不调工具，输入都是读好的数据（ADR-0007）。

每项三种结果：通过、不通过、未知。报告里没有的数、不像数的数、对不上现在代码的报告，一律未知。"""

import math

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"
VERDICTS = {
    FAIL: {"zh": "不能流片", "en": "Not ready to tape out"},
    UNKNOWN: {"zh": "还不知道能不能流片", "en": "Not known yet"},
    PASS: {"zh": "能流片（按开源工具的检查）", "en": "Ready to tape out (by the open-source checks)"},
}
NAMES = {
    "S1": ("逐拍仿真和参考模型一致", "Simulation matches the reference model"),
    "S2": ("形式验证", "Formal proof"),
    "S3": ("综合没有意外的锁存器、没对上的单元、自查错误", "Synthesis: no latches, unmapped cells or errors"),
    "S4": ("布线后的网表再仿真一遍", "Simulation of the routed netlist"),
    "T1": ("建立余量", "Setup slack"),
    "T2": ("保持余量", "Hold slack"),
    "T3": ("信号翻转太慢", "Slow transitions"),
    "T4": ("负载电容超限", "Too much load capacitance"),
    "T5": ("扇出超限", "Too much fanout"),
    "T6": ("没标上延时的线", "Nets without extracted delay"),
    "P1": ("设计规则（布线器、Magic）", "Design rules (router, Magic)"),
    "P2": ("设计规则（KLayout）", "Design rules (KLayout)"),
    "P3": ("版图和电路一致", "Layout matches the circuit"),
    "P4": ("天线", "Antenna"),
    "P5": ("没接上的引脚、断开的电源网", "Disconnected pins and power grid"),
    "P6": ("两套工具写出的版图一样", "Both tools write the same layout"),
    "P7": ("电源压降", "Supply drop"),
    "P8": ("金属密度上限", "Maximum metal density"),
    "R1": ("版图报告对得上现在的代码和设置", "Layout report belongs to this code and settings"),
}
FROM_LAYOUT = ("S3", "S4", "T1", "T2", "T3", "T4", "T5", "T6", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")


def number(d, key):
    """报告里的一个数；没有、不是数、无穷大、非数都当作没有"""
    v = d.get(key) if isinstance(d, dict) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return v


def _table(v):
    return v if isinstance(v, dict) else {}


def _rows(d, key):
    """报告里的一张表；有一行不像样，整张都不算"""
    v = _table(d).get(key)
    return v if isinstance(v, list) and all(isinstance(x, dict) for x in v) else []


def _item(key, result, zh, en, **more):
    names = NAMES[key]
    return dict({"id": key, "name": {"zh": names[0], "en": names[1]}, "result": result, "why": {"zh": zh, "en": en}}, **more)


def _missing(key, what):
    return _item(key, UNKNOWN, "报告里没有：" + "、".join(what), "Not in the report: " + ", ".join(what))


def _zero(key, m, keys):
    """这几个计数都要是 0"""
    vals = {k: number(m, k) for k in keys}
    over = {k: v for k, v in vals.items() if v is not None and v != 0}
    if over:
        text = "、".join("{} = {:g}".format(k, v) for k, v in over.items())
        return _item(key, FAIL, "要是 0：" + text, "Must be 0: " + text, value=max(over.values()), limit=0)
    gone = [k for k, v in vals.items() if v is None]
    if gone:
        return _missing(key, gone)
    return _item(key, PASS, "0 处", "0 found", value=0, limit=0)


def _corners(key, m, stem, corners, worst, bad, zh, en, limit):
    """逐工况看。少一个工况就不能说通过；已经有超的，照样是不通过"""
    vals = {c: number(m, "{}__corner:{}".format(stem, c)) for c in corners}
    have = {c: v for c, v in vals.items() if v is not None}
    if have:
        c = worst(have, key=have.get)
        n = sum(1 for v in have.values() if bad(v))
        if n:
            return _item(key, FAIL, zh.format(v=have[c]) + "，最差在 {}，{} 个工况超".format(c, n),
                         en.format(v=have[c]) + ", worst at {}, {} corners over".format(c, n),
                         value=have[c], limit=limit, corner=c)  # fmt: skip
    gone = [c for c, v in vals.items() if v is None]
    if gone or not have:
        return _missing(key, ["{}（{}）".format(stem, c) for c in gone] or [stem])
    return _item(key, PASS, zh.format(v=have[c]) + "，{} 个工况都看了".format(len(have)),
                 en.format(v=have[c]) + ", all {} corners".format(len(have)), value=have[c], limit=limit, corner=c)  # fmt: skip


def _limited(item, ours, allowed, unit):
    """限值不能比工艺库的松（ADR-0007 第 3 条）"""
    if ours > allowed:
        zh = "限值写成 {:g}{}，比工艺库的 {:g}{} 松，不能靠放宽过关".format(ours, unit, allowed, unit)
        en = "The limit {:g}{} is looser than the process limit {:g}{}".format(ours, unit, allowed, unit)
        return _item(item["id"], FAIL, zh, en, value=ours, limit=allowed)
    return item


def _sim(key, s, belongs):
    cases = _rows(s, "cases")
    if not cases:
        return _item(key, UNKNOWN, "没有仿真结果", "No simulation result")
    if not belongs:
        return _item(key, UNKNOWN, "这份仿真对不上现在的代码或模型，要重跑",
                     "This simulation is not of the current code or model")
    bad = [str(c.get("name")) for c in cases if not (c.get("match") is True or number(c, "mismatches") == 0)]
    n = len(cases)
    if bad:
        return _item(key, FAIL, "对不上的用例：" + "、".join(bad), "Cases that differ: " + ", ".join(bad),
                     value=len(bad), limit=0)
    return _item(key, PASS, "{} 组用例逐拍一致".format(n), "{} cases match on every clock".format(n), value=0, limit=0)


def _formal(f, belongs):
    rows = _rows(f, "properties")
    if not rows:
        return _item("S2", UNKNOWN, "还没做", "Not done yet")
    if not belongs:
        return _item("S2", UNKNOWN, "代码改过，没有重证", "The code changed after this proof")
    states = [p.get("result") for p in rows]
    if FAIL in states:
        return _item("S2", FAIL, "{} 条性质被推翻".format(states.count(FAIL)), "{} properties fail".format(states.count(FAIL)))
    if any(s != PASS for s in states):
        return _item("S2", UNKNOWN, "有没证完的性质", "Some properties are not proven")
    return _item("S2", PASS, "{} 条全部证完".format(len(states)), "All {} proven".format(len(states)))


def _untimed(m, waivers, nets):
    n = number(m, "timing__unannotated_net_filtered__count")
    total = number(m, "timing__unannotated_net__count")
    if n is None or total is None:
        return _missing("T6", ["timing__unannotated_net_filtered__count"])
    if n == 0:
        return _item("T6", PASS, "0 条（另有 {:g} 条没有连线，不算）".format(total),
                     "0 nets ({:g} more have no wire and do not count)".format(total), value=0, limit=0)  # fmt: skip
    named = {x for w in waivers if w["item"] == "T6" for x in w["nets"]}
    if nets is not None and len(nets) == n and set(nets) <= named:
        return _item("T6", PASS, "{:g} 条，都由人写明原因放行".format(n), "{:g} nets, each released by a person".format(n),
                     value=n, limit=0, waived=sorted(nets))  # fmt: skip
    return _item("T6", FAIL, "{:g} 条，没有逐条写明原因".format(n), "{:g} nets without a written reason".format(n),
                 value=n, limit=0)  # fmt: skip


def _drop(m, supply, pct):
    v = number(m, "ir__drop__worst")
    if v is None:
        return _missing("P7", ["ir__drop__worst"])
    lim = supply * pct / 100.0
    zh = "最差 {:.2f} mV，限 {:.0f} mV".format(v * 1e3, lim * 1e3)
    en = "Worst {:.2f} mV, limit {:.0f} mV".format(v * 1e3, lim * 1e3)
    return _item("P7", PASS if 0 <= v <= lim else FAIL, zh, en, value=v, limit=lim)


def _density(d, layers):
    """每层金属空着的部分不能太少。下限不在这里判：填金属是放进整片以后的事"""
    clear = {k: number(d.get("clear_area") if isinstance(d, dict) else None, k) for k in layers}
    gone = [k for k, v in clear.items() if v is None]
    low = {k: v for k, v in clear.items() if v is not None and v < layers[k]}
    if low:
        text = "、".join("{} 空 {:.0f}%，至少 {:.0f}%".format(k, v * 100, layers[k] * 100) for k, v in low.items())
        en = ", ".join("{} {:.0f}% clear, needs {:.0f}%".format(k, v * 100, layers[k] * 100) for k, v in low.items())
        return _item("P8", FAIL, text, en)
    if gone:
        return _missing("P8", gone)
    k = min(clear, key=lambda x: clear[x] - layers[x])
    return _item("P8", PASS, "{} 最满，还空 {:.0f}%，至少要 {:.0f}%".format(k, clear[k] * 100, layers[k] * 100),
                 "{} is fullest, {:.0f}% clear, needs {:.0f}%".format(k, clear[k] * 100, layers[k] * 100),
                 value=clear[k], limit=layers[k])  # fmt: skip


def _belongs(recorded, now):
    """指纹：记录里有，而且和现在的一样"""
    return isinstance(recorded, dict) and bool(recorded) and recorded == now


def judge(design, process, reports):
    """design：设计描述；process：工艺库限值；
    reports：{metrics, sim, gate_sim, formal, density, recorded, now, unannotated}，缺的给 None。
    → {verdict, items, counts}"""
    impl, m = design["implementation"], reports.get("metrics")
    lim = {k: v["value"] for k, v in impl["limits"].items()}
    corners = process["corners"]
    rec, now = _table(reports.get("recorded")), _table(reports.get("now"))
    fresh = {k: _belongs(rec.get(k), now.get(k)) for k in ("sim", "gate_sim", "formal", "layout")}

    def low(v):
        return v < 0

    def over(v):
        return v != 0

    out = [
        _sim("S1", reports.get("sim"), fresh["sim"]),
        _formal(reports.get("formal"), fresh["formal"]),
        _zero("S3", m, ("design__inferred_latch__count", "design__instance_unmapped__count", "synthesis__check_error__count",
                        "design__lint_error__count")),
        _sim("S4", reports.get("gate_sim"), fresh["gate_sim"]),
        _corners("T1", m, "timing__setup__ws", corners, min, low, "余量 {v:.3f} ns", "Slack {v:.3f} ns", 0),
        _corners("T2", m, "timing__hold__ws", corners, min, low, "余量 {v:.3f} ns", "Slack {v:.3f} ns", 0),
        _limited(_corners("T3", m, "design__max_slew_violation__count", corners, max, over, "{v:g} 处", "{v:g} places", 0),
                 lim["max_transition_ns"], process["max_transition_ns"], " ns"),
        _limited(_corners("T4", m, "design__max_cap_violation__count", corners, max, over, "{v:g} 处", "{v:g} places", 0),
                 lim["max_capacitance_pf"], process["max_capacitance_pf"], " pF"),
        _limited(_corners("T5", m, "design__max_fanout_violation__count", corners, max, over, "{v:g} 处", "{v:g} places", 0),
                 lim["max_fanout"], process["max_fanout"], ""),
        _untimed(m, impl.get("waivers", []), reports.get("unannotated")),
        _zero("P1", m, ("route__drc_errors", "magic__drc_error__count", "magic__illegal_overlap__count")),
        _zero("P2", m, ("klayout__drc_error__count",)),
        _zero("P3", m, ("design__lvs_error__count",)),
        _zero("P4", m, ("antenna__violating__nets", "route__antenna_violation__count")),
        _zero("P5", m, ("design__disconnected_pin__count", "design__critical_disconnected_pin__count",
                        "design__power_grid_violation__count")),
        _zero("P6", m, ("design__xor_difference__count",)),
        _drop(m, design["spec"]["supply_v"], lim["supply_drop_pct"]),
        _density(reports.get("density"), process["min_clear_area"]),
    ]  # fmt: skip
    if fresh["layout"]:
        out.append(_item("R1", PASS, "一致", "Yes"))
    else:
        zh, en = "代码或设置改过，版图没有重跑", "The code or settings changed after this layout"
        if not rec.get("layout"):
            zh, en = "没有版图记录", "No layout on record"
        out = [_item(i["id"], UNKNOWN, zh, en) if i["id"] in FROM_LAYOUT else i for i in out]
        out.append(_item("R1", UNKNOWN, zh, en))
    counts = {r: sum(1 for i in out if i["result"] == r) for r in (PASS, FAIL, UNKNOWN)}
    result = FAIL if counts[FAIL] else UNKNOWN if counts[UNKNOWN] else PASS
    return {"result": result, "verdict": VERDICTS[result], "items": out, "counts": counts}
