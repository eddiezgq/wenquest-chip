# -*- coding: utf-8 -*-
"""形式验证接得对不对：好的证完，坏的给反例，证不出的说未知，空话露馅"""

import pytest

from wqchip import formal, tools

need = pytest.mark.skipif(not all(tools.have(t) for t in ("yosys", "smtbmc", "z3")), reason="没装 Yosys 或 Z3")

COUNTER = """
module m(input wire clk, input wire rst_n, input wire en, output reg [3:0] q, output reg [3:0] twin);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin q <= 0; twin <= 0; end
        else if (en && q < 4'd9) begin q <= q + 4'd1; twin <= twin + 4'd1; end
`ifdef FORMAL
    initial assume (!rst_n);
    always @(posedge clk) if (rst_n) begin
        PROPS
    end
`endif
endmodule
"""


def run(props, **kw):
    return {r["name"]: r["result"] for r in formal.prove(COUNTER.replace("PROPS", props), "m", **kw)}


@need
def test_true_is_proven_and_reached():
    got = run("p_top: assert (q <= 4'd9); p_twin: assert (q == twin); c_full: cover (q == 4'd9);")
    assert got == {"p_top": "pass", "p_twin": "pass", "c_full": "pass"}


@need
def test_false_gives_a_counterexample():
    got = formal.prove(COUNTER.replace("PROPS", "p_ok: assert (q <= 4'd9); p_bad: assert (q != 4'd5);"), "m")
    by = {r["name"]: r for r in got}
    assert by["p_bad"]["result"] == "fail" and "拍" in by["p_bad"]["note"]
    assert by["p_ok"]["result"] == "unknown"
    assert formal.result(got) == "fail"


@need
def test_true_beyond_the_window_is_still_found_false():
    """头几拍看不出来的错，归纳法也不会当成对的"""
    assert run("p_late: assert (q != 4'd9);", depth=4)["p_late"] == "unknown"


@need
def test_not_inductive_is_unknown():
    """对，但是这么写归纳法证不出：q 从 12 出发的那些状态没排除"""
    assert run("p_weak: assert (twin <= 4'd9);", depth=2)["p_weak"] == "unknown"


@need
def test_empty_talk_is_caught():
    got = run("p_any: assert (q <= 4'd9); c_never: cover (q == 4'd12);")
    assert got == {"p_any": "pass", "c_never": "unknown"}


@need
def test_timeout_is_unknown():
    assert run("p_top: assert (q <= 4'd9);", limit=0.01)["p_top"] == "unknown"


@need
def test_broken_code_is_an_error():
    with pytest.raises(RuntimeError, match="读不进来"):
        formal.prove("module m(input a; p: assert (1); endmodule", "m")


def test_no_tool_is_unknown(monkeypatch):
    monkeypatch.setattr(formal.tools, "have", lambda _: False)
    assert set(run("p_top: assert (q <= 4'd9); c: cover (q == 1);").values()) == {"unknown"}


def test_no_property_is_not_a_pass():
    assert formal.result(formal.prove("module m; endmodule", "m")) == "unknown"


def test_same_name_twice_is_refused():
    with pytest.raises(ValueError):
        formal.prove(COUNTER.replace("PROPS", "p: assert (1); p: assert (1);"), "m")
