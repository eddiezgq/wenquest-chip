# -*- coding: utf-8 -*-
"""设计描述 → 版图流程（LibreLane）的设置 flow/config.json。设置只在 design.yaml 里改。

用法：python -m wqchip.flow_config 设计目录"""

import json
import os
import sys

import yaml

from .schema import design as D


DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def config(design):
    impl, lim = design["implementation"], design["implementation"]["limits"]
    out = {
        "DESIGN_NAME": design["code"]["top"],
        "VERILOG_FILES": ["dir::../" + f for f in design["code"]["files"]],
        "CLOCK_PORT": design["spec"]["clock"]["port"],
        "CLOCK_PERIOD": design["spec"]["clock"]["period_ns"],
        "FP_SIZING": "relative",
        "FP_CORE_UTIL": impl["core_util_pct"],
        "PL_TARGET_DENSITY_PCT": impl["density_pct"],
        "RT_MAX_LAYER": impl["max_layer"],
        "MAX_TRANSITION_CONSTRAINT": lim["max_transition_ns"]["value"],
        "MAX_CAPACITANCE_CONSTRAINT": lim["max_capacitance_pf"]["value"],
        "MAX_FANOUT_CONSTRAINT": lim["max_fanout"]["value"],
    }
    with open(os.path.join(DATA, impl["process"] + ".yaml"), encoding="utf-8") as f:
        extra = dict(yaml.safe_load(f).get("flow", {}), **impl.get("flow", {}))
    twice = sorted(set(extra) & set(out))
    if twice:
        raise D.DesignError(["implementation.flow 里的 {} 已经由别的字段决定，删掉".format("、".join(twice))])
    out.update(extra)
    return out


def text(design):
    return json.dumps(config(design), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    with open(os.path.join(sys.argv[1], "flow", "config.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text(D.load(sys.argv[1])))
