# -*- coding: utf-8 -*-
"""演示：AI 交单子时一起交一小段“怎么用这颗芯片”，写明每一步该看到什么。程序用参考模型走一遍，看到的和它说的不一样，
就是它没弄懂自己拼的东西，退回去改（X3 细则 D6）。走过的波形画在确认页上。"""

from ..live import Live, LiveError

LIMIT = 1_000_000  # 一段演示最多走几拍


def _int(v, what):
    if isinstance(v, bool) or not isinstance(v, int):
        raise LiveError("{} 要写整数".format(what))
    return v


def _whole(steps):
    return [s for s in steps if isinstance(s, dict)] if isinstance(steps, list) else []


def run(chip, steps):
    """→ (Live, 每一步的说明, 毛病)"""
    regs = {r["name"]: r["addr"] for r in chip.d["spec"].get("registers", [])}
    live, told, bad, seen = Live(chip), [], [], 0

    def addr(s):
        if s.get("reg") not in regs:
            raise LiveError("没有 {} 这个寄存器".format(s.get("reg")))
        return regs[s["reg"]]

    def match(what, got, want):
        nonlocal seen
        seen += 1
        if got != want:
            raise LiveError("{}：你说是 {}，实际是 {}".format(what, want, got))

    def tell(zh, en):
        told.append({"zh": zh, "en": en, "at": len(live.words)})

    for k, s in enumerate(_whole(steps), 1):
        op = s.get("op")
        try:
            if op == "write":
                live.write(addr(s), _int(s.get("value"), "value"))
                tell("主控把 {} 写成 {}".format(s["reg"], s["value"]), "Host writes {} to {}".format(s["value"], s["reg"]))
            elif op == "read":
                got = live.read(addr(s))
                if "expect" in s:
                    match("读 {}".format(s["reg"]), got, _int(s["expect"], "expect"))
                tell("主控读 {}，得到 {}".format(s["reg"], got), "Host reads {}: {}".format(s["reg"], got))
            elif op == "set":
                pins = s.get("pins") if isinstance(s.get("pins"), dict) else {}
                live.set(**pins).tick()
                tell("引脚 " + "、".join("{} 变成 {}".format(n, v) for n, v in pins.items()),
                     "Pin " + ", ".join("{} goes to {}".format(n, v) for n, v in pins.items()))
            elif op == "wait":
                n = _int(s.get("clocks"), "clocks")
                if n < 0 or len(live.words) + n > LIMIT:
                    raise LiveError("等得太久，全程最多 {} 拍".format(LIMIT))
                live.tick(n)
                us = n * chip.d["spec"]["clock"]["period_ns"] / 1000
                tell("等 {} 拍（{:g} 微秒）".format(n, us), "Wait {} clocks ({:g} us)".format(n, us))
            elif op == "turn":
                live.turn(s.get("a"), s.get("b"), _int(s.get("edges"), "edges"), _int(s.get("clocks", 40), "clocks"))
                tell("编码器{}转 {} 个边沿".format("正" if s["edges"] > 0 else "反", abs(s["edges"])),
                     "Encoder turns {} {} edges".format("forward" if s["edges"] > 0 else "back", abs(s["edges"])))
            elif op == "pulses":
                live.pulses(s.get("pin"), *(_int(s.get(x), x) for x in ("count", "high", "low")))
                tell("{} 来 {} 个脉冲，周期 {} 拍".format(s["pin"], s["count"], s["high"] + s["low"]),
                     "{} gets {} pulses, {} clocks apart".format(s["pin"], s["count"], s["high"] + s["low"]))
            elif op == "encoder":
                live.encoder(s.get("block"), _int(s.get("value"), "value"))
                tell("绝对值编码器转到 {}".format(s["value"]), "Absolute encoder moves to {}".format(s["value"]))
            elif op == "expect_pins":
                pins = s.get("pins") if isinstance(s.get("pins"), dict) else {}
                for n, v in pins.items():
                    if n not in live.out:
                        raise LiveError("没有 {} 这个输出引脚".format(n))
                    match("引脚 " + n, live.out[n], v)
                tell("这时 " + "、".join("{} 是 {}".format(n, v) for n, v in pins.items()),
                     "Now " + ", ".join("{} is {}".format(n, v) for n, v in pins.items()))
            elif op == "expect_pulses":
                if s.get("pin") not in live.out:
                    raise LiveError("没有 {} 这个输出引脚".format(s.get("pin")))
                match("{} 出的脉冲个数".format(s["pin"]), live.rises(s["pin"]), _int(s.get("count"), "count"))
                tell("{} 到现在出了 {} 个脉冲".format(s["pin"], s["count"]), "{} has given {} pulses so far".format(s["pin"], s["count"]))
            elif op == "expect_bytes":
                k_, wire = s.get("block"), None
                if k_ in chip.blocks and chip.blocks[k_].TYPE == "uart":
                    wire = chip.conn[k_, "div"][0].value
                if not wire:
                    raise LiveError("{} 不是串口，或者波特率不是固定的".format(k_))
                want = s.get("bytes") if isinstance(s.get("bytes"), list) else []
                got = live.serial(k_, max(4, wire))
                if not want or not any(got[i : i + len(want)] == want for i in range(len(got))):
                    raise LiveError("串口发出的字节里没有连着的 {}，实际发出：{}".format(want, got[-24:]))
                seen += 1
                tell("串口发出 " + " ".join("{:02X}".format(x) for x in want), "Serial port sends " + " ".join("{:02X}".format(x) for x in want))
            else:
                raise LiveError("不认识 {} 这种步骤".format(op))
        except (LiveError, KeyError, ValueError, TypeError) as e:
            bad.append("演示第 {} 步（{}）：{}".format(k, op, e))
            break  # 后面的步骤都接着这一步，不往下走
        if len(live.words) > LIMIT:
            bad.append("演示太长，全程最多 {} 拍".format(LIMIT))
            break
    if not bad and not seen:
        bad.append("演示里没有一步写了该看到什么：至少要有一处 expect")
    return live, told, bad
