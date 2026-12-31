# -*- coding: utf-8 -*-
"""版图流程里自己补的那一步：弱单元换大一号，只换号，不动逻辑"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "layout"))
import upsize  # noqa: E402

HAVE = {"nor2": (1, 2, 4, 8), "nor3": (1, 2, 4), "a222oi": (1,), "and2": (0, 1, 2, 4), "dfrtp": (1, 2, 4), "buf": (1, 2, 4), "o21ai": (0, 1, 2, 4)}
LIB = "\n".join("module sky130_fd_sc_hd__{}_{} (a);".format(b, n) for b, ns in HAVE.items() for n in ns)


def gate(base, name, out, *ins):
    pins = ["    .{}({})".format(p, n) for p, n in zip("ABCDEFG", ins, strict=False)]
    return "  sky130_fd_sc_hd__{} {} (\n{},\n    .{}({})\n  );\n".format(base, name, ",\n".join(pins), "Y" if base != "dfrtp_1" else "Q", out)


def chip(first, loads):
    return "module t;\n" + first + "".join(gate("buf_1", "_{}_".format(k), "o{}".format(k), "n") for k in range(loads)) + "endmodule\n"


def kind(text):
    return re.search(r"sky130_fd_sc_hd__(\w+) (?:_x_|\\\S+ )", text).group(1)


def test_weak_gates_grow_with_the_load():
    for base, loads, want in (("nor2_1", 1, "nor2_1"), ("nor3_1", 1, "nor3_2"), ("nor3_1", 2, "nor3_4"),
                              ("nor2_1", 2, "nor2_2"), ("nor2_1", 3, "nor2_4"), ("nor2_1", 4, "nor2_4"),
                              ("nor2_8", 2, "nor2_8"), ("o21ai_0", 1, "o21ai_1"), ("and2_0", 5, "and2_1"), ("and2_0", 6, "and2_2"),
                              ("dfrtp_1", 5, "dfrtp_1"), ("dfrtp_1", 11, "dfrtp_4"), ("a222oi_1", 9, "a222oi_1")):  # fmt: skip
        new, _ = upsize.upsize(chip(gate(base, "_x_", "n", "a", "b"), loads), LIB)
        assert kind(new) == want, (base, loads)


def test_only_the_size_changes():
    old = chip(gate("nor2_1", "\\u.x[3] ", "n", "\\u.q [2]", "b"), 2)
    new, done = upsize.upsize(old, LIB)
    assert new != old and new.replace("nor2_2", "nor2_1") == old
    assert sum(done.values()) == 1 and "buf_2" not in new


def test_odd_names_count_as_loads():
    text = "module t;\n" + gate("nor2_1", "_x_", "\\u.n [4]", "a", "b")
    text += gate("buf_1", "_1_", "p", "\\u.n [4]") + gate("buf_1", "_2_", "q", "\\u.n [4]")
    assert kind(upsize.upsize(text, LIB)[0]) == "nor2_2"
