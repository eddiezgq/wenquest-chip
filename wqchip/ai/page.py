# -*- coding: utf-8 -*-
"""确认页（X3 细则 D6）：用大白话说这颗芯片会怎么动、每个引脚和寄存器干什么、每个数从哪来，附演示波形。
一个网页文件，中英切换，不联网。人看完点头，才去出版图。内容全由程序写，AI 写的只有名字、用途和各处说明。"""

import html

from ..blocks import LIBRARY

E = html.escape
OUTCOME = {"ready": ("做好了，等你确认", "Ready for you to confirm"), "ask": ("要先问你", "Questions for you"),
           "cannot": ("做不了", "Cannot be done"), "stuck": ("没做成", "Not finished")}  # fmt: skip
FROM = {"said": ("你说的", "You said"), "worked": ("由你说的算出来", "Worked out from what you said"), "default": ("你没说，用默认值", "Not said, default used")}
ACCESS = {"rw": ("可读可写", "read/write"), "ro": ("只读", "read only"), "const": ("固定值", "fixed"), "w1c": ("来事件变 1，写 1 清除", "set by event, write 1 to clear"),
          "load": ("可读，写入就装进去", "read, write to load"), "pulse": ("写 1 触发一次", "write 1 to trigger")}  # fmt: skip
CSS = """
:root{--bg:#fff;--ink:#17212b;--dim:#5c6b7a;--line:#d5dde5;--soft:#f3f6f9;--blue:#0b5cad;--amber:#8a5200;--amberbg:#fff4e0;--wave:#0b6e4f}
@media(prefers-color-scheme:dark){:root{--bg:#12181f;--ink:#e6ecf2;--dim:#9aa9b8;--line:#2f3b47;--soft:#1a222b;--blue:#79b8ff;--amber:#ffca7a;--amberbg:#33270f;--wave:#5fd3a8}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 system-ui,"PingFang SC","Microsoft YaHei",sans-serif}
main{max-width:960px;margin:0 auto;padding:28px 20px 60px}h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 10px}
.dim{color:var(--dim)}.req{background:var(--soft);border-left:4px solid var(--blue);padding:12px 16px;margin:16px 0}
.state{display:inline-block;font-weight:600;color:var(--blue)}.warn{background:var(--amberbg);color:var(--amber);padding:10px 14px;margin:14px 0}
table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:7px 10px;border-bottom:1px solid var(--line)}th{font-weight:600;color:var(--dim);font-size:14px}
.wide{overflow-x:auto}code{font-family:ui-monospace,Consolas,monospace;font-size:14px}ol,ul{padding-left:24px}button{font:inherit;padding:4px 14px;border:1px solid var(--line);background:var(--soft);color:var(--ink);cursor:pointer}
button:focus-visible{outline:3px solid var(--blue)}.top{display:flex;justify-content:space-between;gap:16px;align-items:start}.default td{background:var(--amberbg)}
svg text{fill:var(--ink);font-size:12px}svg .w{stroke:var(--wave);fill:none;stroke-width:1.5}svg .b{fill:var(--wave);opacity:.35}svg .g{stroke:var(--line)}
body.zh [lang=en],body.en [lang=zh]{display:none}
"""


def two(zh, en):
    return '<span lang="zh">{}</span><span lang="en">{}</span>'.format(E(str(zh)), E(str(en)))


def both(d):
    return two(d["zh"], d["en"])


def table(head, rows, cls=None):
    t = "<div class=wide><table><tr>" + "".join("<th>{}</th>".format(two(*h)) for h in head) + "</tr>"
    for i, r in enumerate(rows):
        t += "<tr{}>".format(" class={}".format(cls[i]) if cls and cls[i] else "") + "".join("<td>{}</td>".format(c) for c in r) + "</tr>"
    return t + "</table></div>"


def wave(live, told, lo, hi, cols=760):
    """一段波形。一列里变过不止一次的画成色块，意思是“在动”，不假装看得清"""
    pins = [p["name"] for p in live.c.d["spec"]["pins"] if p["name"] in live.pin or p["name"] in live.outs[0]]
    n, x0, rowh = max(1, hi - lo), 110, 26
    step = max(1.0, n / cols)
    w = cols / n
    t = ['<svg viewBox="0 0 {} {}" role="img" aria-label="waveform">'.format(x0 + cols + 10, rowh * len(pins) + 30)]
    for k in told:
        if lo <= k["at"] <= hi:
            x = x0 + (k["at"] - lo) * w
            t.append('<line class=g x1="{0:.1f}" x2="{0:.1f}" y1="0" y2="{1}"/>'.format(x, rowh * len(pins)))
    for r, p in enumerate(pins):
        row = live.words if p in live.pin else live.outs
        base = r * rowh + 21
        t.append('<text x="0" y="{}">{}</text>'.format(base - 3, E(p)))
        v = [row[i][p] for i in range(lo, hi)]
        pts, c = [], 0.0
        while c < n:
            a, b = int(c), min(n, max(int(c) + 1, int(c + step)))
            piece = v[a:b]
            moves = sum(1 for i in range(max(a, 1), b) if v[i] != v[i - 1])
            x, y = x0 + a * w, base - 15 * piece[-1]
            if moves > 1:
                t.append('<rect class=b x="{:.1f}" y="{}" width="{:.1f}" height="15"/>'.format(x, base - 15, max(1.0, (b - a) * w)))
            if not pts or pts[-1][1] != y:
                if pts:
                    pts.append((x, pts[-1][1]))
                pts.append((x, y))
            c += step
        pts.append((x0 + cols, pts[-1][1]))
        t.append('<polyline class=w points="{}"/>'.format(" ".join("{:.1f},{}".format(*q) for q in pts)))
    us = 1e-3 * live.c.d["spec"]["clock"]["period_ns"]
    t.append('<text x="{}" y="{}">{:.4g} µs</text>'.format(x0, rowh * len(pins) + 24, lo * us))
    t.append('<text x="{}" y="{}" text-anchor="end">{:.4g} µs</text></svg>'.format(x0 + cols, rowh * len(pins) + 24, hi * us))
    return "<div class=wide>" + "".join(t) + "</div>"


def closer(live):
    """挑一小段看清楚：普通输出引脚头一回动的前后"""
    bus = set()
    for k, b in live.c.blocks.items():
        if b.TYPE in ("spi_slave", "i2c_slave"):
            bus |= {n for n, w in live.c.outs.items() if any(x.src and x.src.startswith(k + ".") for x in w)}
    names = [n for n in live.c.outs if n not in bus] or list(live.c.outs)
    at = next((i for i in range(20, len(live.outs)) if any(live.outs[i][n] != live.outs[i - 1][n] for n in names)), 0)
    lo = max(0, at - 60)
    return lo, min(len(live.outs), lo + 1000)


def _ready(r):
    d, chip = r["design"], r["chip"]
    s, out = d["spec"], []
    out.append("<h2>{}</h2>".format(two("它会怎么动", "What it does")))
    out.append("<p>{}</p>".format(both(s["purpose"])))
    out.append("<p class=dim>{}</p>".format(two("上面这句是 AI 写的，另一遍核对过，但不是跑出来的。", "The sentence above was written by the AI and checked in a second pass, not simulated.")))
    out.append("<p class=dim>{}</p>".format(two("下面每一步都是程序在模型上真跑出来的，不是写出来的。", "Every step below was actually run on the model.")))
    out.append("<ol>" + "".join("<li>{}</li>".format(both(k)) for k in r["told"]) + "</ol>")
    out.append("<h2>{}</h2>".format(two("波形：全程", "Waveform: whole run")))
    out.append(wave(r["live"], r["told"], 0, len(r["live"].outs)))
    lo, hi = closer(r["live"])
    out.append("<h2>{}</h2>".format(two("波形：输出头一回动的那一段", "Waveform: when the outputs first move")))
    out.append(wave(r["live"], r["told"], lo, hi))
    out.append("<p class=dim>{}</p>".format(two("色块表示那段时间里变得太快，画不开。竖线是上面一步步的分界。", "A shaded block means the signal changes too fast to draw. Vertical lines separate the steps.")))
    out.append("<h2>{}</h2>".format(two("你说的每一句，落在哪", "Where each thing you said went")))
    why = {x["quote"]: x.get("why", "") for x in r["review"]}
    rows = [(E(x["quote"]), "<code>{}</code>".format(E(str(x["where"])))) for x in r["demands"]]
    rows += [(E(x["quote"]), two("不用做：", "Not needed: ") + E(str(x.get("why", "")))) for x in r["outside"]]
    out.append(table([("你说的", "You said"), ("由谁来做", "Done by")], rows))
    out.append("<details><summary>{}</summary>{}</details>".format(two("另一遍核对的意见", "Second check"), table(
        [("你说的", "You said"), ("核对", "Check")], [(E(k), E(v)) for k, v in why.items()])))  # fmt: skip
    out.append("<h2>{}</h2>".format(two("每个数从哪来", "Where each number comes from")))
    out.append("<p>{}</p>".format(two("底色不同的是你没说、程序用了默认值的，请看一眼合不合适。", "Highlighted rows were not in your request; please check that the defaults suit you.")))
    rows, cls = [], []
    for x in r["sources"]:
        detail = "" if x["from"] == "default" else E(x["detail"])
        rows.append(("{}<br><code class=dim>{}</code>".format(both(x["what"]), E(x["at"])), E(str(x["value"])), two(*FROM[x["from"]]), detail))
        cls.append("default" if x["from"] == "default" else None)
    out.append(table([("哪个数", "Number"), ("值", "Value"), ("出处", "Source"), ("原话或算式", "Quote or sum")], rows, cls))
    out.append("<h2>{}</h2>".format(two("引脚", "Pins")))
    out.append(table([("名字", "Name"), ("方向", "Direction"), ("干什么", "Purpose")], [
        ("<code>{}</code>".format(E(p["name"])), two(*(("输入", "in") if p["dir"] == "in" else ("输出", "out"))), both(p)) for p in s["pins"]]))  # fmt: skip
    if s.get("registers"):
        out.append("<h2>{}</h2>".format(two("寄存器", "Registers")))
        rows = [("0x{:02X}".format(g["addr"]), "<code>{}</code>".format(E(g["name"])), E(f["bits"]), both(f), two(*ACCESS[f.get("access", g["access"])]), str(g["reset"]) if i == 0 else "")
                for g in s["registers"] for i, f in enumerate(g["fields"])]  # fmt: skip
        out.append(table([("地址", "Address"), ("名字", "Name"), ("位", "Bits"), ("干什么", "Purpose"), ("怎么用", "Access"), ("复位值", "Reset")], rows))
    out.append("<h2>{}</h2>".format(two("用了哪些功能块", "Blocks used")))
    out.append(table([("块", "Block"), ("做什么", "What it does")], [("<code>{}</code> {}".format(E(b["id"]), two(*LIBRARY[b["type"]].TITLE)), two(*LIBRARY[b["type"]].ABOUT)) for b in d["blocks"]]))
    e = r["estimate"]
    out.append("<h2>{}</h2>".format(two("查过什么，没查什么", "What was checked and what was not")))
    out.append("<ul><li>{}</li><li>{}</li><li>{}</li><li>{}</li></ul>".format(
        two("代码和参考模型逐拍一样。", "Code and reference model agree on every clock."),
        two("{} 条性质用数学方法证过。".format(r["proofs"]), "{} properties proven.".format(r["proofs"])),
        two("估算：约 {} 个单元、{:.0f} µm²，最慢约能跑到 {:.0f} MHz。只是估算，真数以版图为准。".format(e["cells"], e["area_um2"], e["max_mhz"]),
            "Estimate: about {} cells, {:.0f} µm², {:.0f} MHz at the slowest corner. The layout gives the real numbers.".format(e["cells"], e["area_um2"], e["max_mhz"])),
        two("还没查：版图、最终时序、功耗。你确认以后才做。", "Not checked yet: layout, final timing, power. These follow after you confirm.")))  # fmt: skip
    if chip.unused:
        out.append("<p class=dim>{}<code>{}</code></p>".format(two("块里有、这颗没用到的输出：", "Block outputs not used here: "), E("、".join(chip.unused))))
    return "".join(out)


def render(r):
    """loop.run 的结果 → 网页文字"""
    st = r["status"]
    title = r["design"]["title"] if st == "ready" else {"zh": "问渠芯片", "en": "WenQuest Chip"}
    t = ["<!DOCTYPE html><html lang=zh-CN><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{}</title><style>{}</style></head>".format(
        E(title["zh"]), CSS), "<body class=zh><main><div class=top><div><h1>{}</h1><span class=state>{}</span></div>".format(both(title), two(*OUTCOME[st])),
        "<button type=button onclick=\"document.body.className=document.body.className=='zh'?'en':'zh'\">中文 / English</button></div>",
        "<div class=req>{}</div>".format(E(r["requirement"]))]  # fmt: skip
    if st == "ready":
        t.append("<p class=warn>{}</p>".format(both(r["design"]["notice"])))
        t.append(_ready(r))
    elif st == "ask":
        t.append("<ol>" + "".join("<li>{}</li>".format(both(a)) for a in r["asks"]) + "</ol>")
        t.append("<p>{}</p>".format(two("把答案补进上面那段话，再来一次。", "Add the answers to your request and try again.")))
    elif st == "cannot":
        t.append("<ul>" + "".join("<li>{} <span class=dim>“{}”</span></li>".format(both(c["what"]), E(c["quote"])) for c in r["cannot"]) + "</ul>")
        t.append("<p>{}</p>".format(two("现在只做单时钟、不超过 50 MHz、几千门的数字芯片。", "For now: digital chips with one clock up to 50 MHz and a few thousand gates.")))
    else:
        t.append("<p>{}</p><ul>".format(two("试了 {} 轮，还有这些没过：".format(len(r["rounds"])), "After {} rounds these are still open:".format(len(r["rounds"])))))
        t.append("".join("<li>{}</li>".format(E(p)) for p in r["problems"]) + "</ul>")
    t.append("<p class=dim>{}</p></main></body></html>\n".format(two("起草：" + r["by"], "Drafted by " + r["by"])))
    return "".join(t)
