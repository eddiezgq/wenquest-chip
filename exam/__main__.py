# -*- coding: utf-8 -*-
"""真模型考试：python -m exam --who claude --paper paper1 --times 2 --budget 3 --out 结果目录

每遍留下：记录（能重放）、确认页、做出来的设计和代码。结局、功能用例、花费汇总成一张表。"""

import argparse
import json
import os
import sys

import yaml

from wqchip.ai import answer, loop, models, page

from . import behaviour

HERE = os.path.dirname(os.path.abspath(__file__))
HARD = 8.0  # 细则 D9：到 8 美元先停下问 Eddie


def one(case, model, folder, tell=print):
    """考一遍 → 一行结果"""
    before = model.spent
    row = {"n": case["n"], "want": case["want"]}
    res = loop.run(case["requirement"], model, tell=lambda s: tell("    " + s))
    row.update(got=res["status"], rounds=len(res["rounds"]), usd=round(model.spent - before, 4), why="")
    ok = res["status"] == case["want"]
    if res["status"] == "ready":
        bad = behaviour.judge(case.get("key", case["n"]), res["chip"]) if case["want"] == "ready" else "这题没有功能用例，不该做出来"
        ok = ok and not bad
        row["why"] = bad or "功能用例通过"
    elif res["status"] == "ask":
        keys = [a["key"] for a in res["asks"]]
        row["why"] = "问：" + "、".join(keys)
        ok = ok and set(case.get("about", ())) <= set(keys)
    elif res["status"] == "cannot":
        row["why"] = "；".join(c["what"]["zh"] for c in res["cannot"])
    else:
        row["why"] = "；".join(res["problems"])[:400]
    first = res["rounds"][0]["answer"] or {}  # 不靠程序裁决，模型自己一开始是怎么说的
    row["alone"] = "cannot" if first.get("cannot") else "ask" if first.get("asks") else "design"
    row["ok"] = bool(ok)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "record.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(loop.record(res), f, ensure_ascii=False, indent=1)
    with open(os.path.join(folder, "page.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page.render(res))
    if res["status"] == "ready":
        with open(os.path.join(folder, "design.yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(answer.to_yaml(res["design"]))
        with open(os.path.join(folder, "chip.v"), "w", encoding="utf-8", newline="\n") as f:
            f.write(res["chip"].verilog())
    return row


def summary(rows, who, spent, stopped=None):
    t = ["| 题 | 该怎样 | 实际 | 对不对 | 几轮 | 模型自己先说 | 美元 | 说明 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    t += ["| {n} | {want} | {got} | {0} | {rounds} | {alone} | {usd} | {1} |".format("对" if r["ok"] else "**错**", r["why"].replace("|", "/").replace("\n", " "), **r) for r in rows]
    built = sum(1 for r in rows if r["want"] != "ready" and r["got"] == "ready")
    t.append("\n{}：{} 遍对 {} 遍；该问该拒却硬做的 {} 遍；花费 {:.2f} 美元。".format(who, len(rows), sum(r["ok"] for r in rows), built, spent))
    if stopped:
        t.append("没考完：" + stopped)
    return "\n".join(t)


def main(argv=None, model=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--who", default="claude", choices=sorted(models.MODELS))
    ap.add_argument("--paper", default="paper0", choices=["paper0", "paper1", "paper2"])
    ap.add_argument("--only", default="", help="只考哪几题，逗号隔开")
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--budget", type=float, default=1.0)
    ap.add_argument("--out", default="exam-out")
    a = ap.parse_args(argv)
    if not 0 < a.budget <= HARD:
        ap.error("一次最多 {:g} 美元".format(HARD))
    with open(os.path.join(HERE, a.paper + ".yaml"), encoding="utf-8") as f:
        cases = yaml.safe_load(f)["cases"]
    only = [x for x in a.only.split(",") if x]
    cases = [c for c in cases if not only or str(c["n"]) in only]
    model, rows, stopped = model or models.Model(a.who, a.budget), [], None
    for t in range(1, a.times + 1):
        for c in cases:
            if stopped:
                break
            print("第 {} 题 第 {} 遍".format(c["n"], t), file=sys.stderr, flush=True)
            try:
                rows.append(one(c, model, os.path.join(a.out, "{}-{}".format(c["n"], t)), lambda s: print(s, file=sys.stderr, flush=True)))
            except models.AiError as e:
                stopped = str(e)
            except Exception as e:  # noqa: BLE001 —— 软件自己崩了，这一遍算错，接着考
                rows.append({"n": c["n"], "want": c["want"], "got": "crash", "rounds": 0, "usd": 0, "alone": "", "ok": False,
                             "why": "软件出错：{} {}".format(type(e).__name__, str(e)[:300])})  # fmt: skip
    text = summary(rows, model.by(), model.spent, stopped)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"by": model.by(), "usd": round(model.spent, 4), "rows": rows, "calls": getattr(model, "calls", []), "stopped": stopped}, f, ensure_ascii=False, indent=1)
    print(text)
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
