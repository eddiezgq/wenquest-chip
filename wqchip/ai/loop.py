# -*- coding: utf-8 -*-
"""一段话 → 芯片（X3 细则 D2、D4、D5）。四种结局：

ready 做好了，等人看确认页；ask 要问你；cannot 做不了；stuck 试完几轮还过不了检查。没有“差不多”。
模型只交单子；每一轮的单子和没过的地方都留在记录里，照记录能重放。"""

import copy
import json
import random

from .. import cosim, estimate, formal, verify
from ..blocks import LIBRARY
from . import answer, catalog, demo, say

ROUNDS = 4
MAX_CELLS = 8000  # V1 的范围：几千门
READY, ASK, CANNOT, STUCK = "ready", "ask", "cannot", "stuck"


def _noise(live, n=3000, seed=1):
    """演示的激励后面接一段乱给的输入：代码和参考模型要逐拍一样"""
    r, pins, words = random.Random(seed), list(live.c.pins_in), []
    w = dict(live.words[-1])
    for _ in range(n):
        for p in pins:
            if r.random() < 0.15:
                w[p] = r.getrandbits(1)
        words.append(dict(w))
    return words


def replay_cases(chip, steps, keep=60_000):
    """演示走过的每一拍 → 用例（布线后的网表也用它，所以不要太长）"""
    live, _, bad = demo.run(chip, steps)
    if bad:
        raise RuntimeError("；".join(bad))
    head = live.words[:keep]
    live.words = head
    return {"演示": head, "乱给输入": head[:20] + _noise(live, 6000)}


def simulate(chip, live, keep=200_000):
    """代码和参考模型逐拍比 → 毛病。演示太长只比前面一段"""
    words = live.words[:keep]
    words = words + _noise(live) if len(words) == len(live.words) else words
    ins = [(chip.rst, 1)] + [(n, 1) for n in chip.pins_in]
    outs = [(n, 1) for n in chip.outs]
    got = cosim.run(chip.verilog(), chip.d["code"]["top"], ins, outs, words, clk=chip.clk)
    bad = cosim.differences(got, chip.run(words))
    return ["仿真：代码和参考模型有 {} 处不一样".format(len(bad))] if bad else []


def prove(chip):
    """每一块按实际参数重新证一遍 → (毛病, 条数)"""
    bad, n, seen = [], 0, {}
    for k, b in chip.blocks.items():
        code = b.verilog("m")
        if code not in seen:
            seen[code] = verify.block(b)
        rows = seen[code]
        n += len(rows)
        if formal.result(rows) != formal.PASS:
            r = next(x for x in rows if x["result"] != formal.PASS)
            bad.append("形式验证：块 {} 的“{}”是{}".format(k, b.PROPS[r["name"]][0], "不成立" if r["result"] == formal.FAIL else "未知"))
    return bad, n


def size(chip):
    mhz = 1000 / chip.d["spec"]["clock"]["period_ns"]
    e = estimate.run([chip.verilog()], chip.d["code"]["top"], chip.d["implementation"]["process"])
    bad = []
    if e["cells"] > MAX_CELLS:
        bad.append("太大：约 {} 个单元，V1 只做 {} 个以内。看看位数是不是给多了".format(e["cells"], MAX_CELLS))
    if e["max_mhz"] < mhz:
        bad.append("太慢：估算最慢工况只能跑到 {:.0f} MHz，时钟要 {:g} MHz。看看计数器、计时器的位数能不能减".format(e["max_mhz"], mhz))
    return bad, e


def facts(chip, told, sources):
    """给验收员看的芯片说明：除了要它核对的那句用途，全由程序写"""
    s = chip.d["spec"]
    return {
        "设计员写的用途（要核对）": s["purpose"]["zh"],
        "时钟MHz": round(1000 / s["clock"]["period_ns"], 6),
        "引脚": [{k: p[k] for k in ("name", "dir", "from", "zh") if k in p} for p in s["pins"]],
        "寄存器": s.get("registers", []),
        "功能块": [{"id": b["id"], "块": LIBRARY[b["type"]].TITLE[0], "做什么": LIBRARY[b["type"]].ABOUT[0], "参数": chip.blocks[b["id"]].p, "输入": b.get("ports", {})}
                for b in chip.d["blocks"]],  # fmt: skip
        "没说所以用默认值的": [x["at"] for x in sources if x["from"] == "default"],
        "实际跑出来的": [t["zh"] for t in told],
    }


def review(ans, requirement, chip):
    """验收员的单子 → (毛病, 各条)。引的原话要是真的，每一小句都要看过"""
    rows = [r for r in (ans or {}).get("rows") or [] if isinstance(r, dict)] if isinstance(ans, dict) else []
    real = [r for r in rows if say.quoted(r.get("quote"), requirement)]
    if not real or ans.get("purpose_ok") not in ("yes", "no"):  # 用途没核对，也算没验完
        return None, []
    said = [] if ans["purpose_ok"] == "yes" else ["用途说明写错了：{}。改说明，或者把芯片改成真做得到".format(ans.get("purpose_wrong"))]
    return said + ["验收：“{}”没做到：{}".format(r["quote"], r.get("why")) for r in real if r.get("met") != "yes"], real


def check(ans, requirement, g, checks=None):
    """一张单子过一遍全部检查 → rep（answer.check 的结果，另加 told、live、estimate、proofs）"""
    rep = answer.check(ans, requirement, g)
    rep.update(told=[], live=None, estimate=None, proofs=0)
    if rep["status"] != "ok":
        return rep
    chip, bad = rep["chip"], rep["problems"]
    rep["live"], rep["told"], miss = demo.run(chip, ans.get("demo"))
    bad += miss
    bad += simulate(chip, rep["live"])
    slow, rep["estimate"] = size(chip)
    bad += slow
    if not bad:  # 最费时间的放最后
        wrong, rep["proofs"] = prove(chip)
        bad += wrong
    if bad:
        rep["status"] = "fix"
    return rep


def run(requirement, model, rounds=ROUNDS, tell=lambda _: None):
    """→ 结果（见 result 的各项）。模型调不通会往外抛 AiError"""
    g = catalog.guide()
    cat = catalog.build(g)
    log, feedback, rep = [], None, None
    res = {"requirement": requirement, "status": STUCK, "asks": [], "cannot": [], "problems": [], "rounds": log, "by": model.by()}
    for n in range(1, rounds + 1):
        ans = model.design(requirement, copy.deepcopy(cat), feedback)
        rep = check(ans, requirement, g)
        row = {"answer": ans, "status": rep["status"], "problems": list(rep["problems"]), "review": None}
        log.append(row)
        if rep["status"] in (ASK, CANNOT):
            tell("第 {} 轮：{}".format(n, "要问人" if rep["status"] == ASK else "做不了"))
            res.update(status=rep["status"], asks=rep["asks"], cannot=rep["cannot"], problems=[])
            return res
        if rep["status"] == "ok":
            for _ in range(2):  # 验收员没答好，再请一次；还不行就不能算验过
                row["review"] = model.review(requirement, facts(rep["chip"], rep["told"], rep["sources"]))
                miss, seen = review(row["review"], requirement, rep["chip"])
                if miss is not None:
                    break
            else:
                miss, seen = ["验收没做成：验收员没有交出能用的结果"], []
            row["problems"] = miss
            if not miss:
                res.update(status=READY, problems=[], design=rep["design"], chip=rep["chip"], sources=rep["sources"], told=rep["told"],
                           live=rep["live"], estimate=rep["estimate"], proofs=rep["proofs"], review=seen, demands=ans.get("demands"),
                           outside=ans.get("outside") or [], demo=ans.get("demo"))  # fmt: skip
                tell("第 {} 轮：全过了".format(n))
                return res
            row["status"] = "fix"
        tell("第 {} 轮：{} 处要改".format(n, len(row["problems"])))
        feedback = {"answer": ans, "problems": row["problems"]}
        res["problems"] = row["problems"]
    return res


KEEP = ("requirement", "status", "asks", "cannot", "problems", "rounds", "by", "sources", "told", "estimate", "proofs", "review", "demands", "outside", "demo")


def record(res):
    """能存盘的那部分：每次运行都留"""
    return json.loads(json.dumps({k: res[k] for k in KEEP if k in res}, ensure_ascii=False))


class Replay:
    """照记录重放：同样的单子再过一遍今天的检查。不调模型"""

    def __init__(self, rec):
        self.rounds, self.at, self.name = rec["rounds"], -1, rec["by"]

    def design(self, requirement, cat, feedback):
        self.at += 1
        return self.rounds[self.at]["answer"] if self.at < len(self.rounds) else None

    def review(self, requirement, facts_):
        return self.rounds[self.at]["review"]

    def by(self):
        return self.name
