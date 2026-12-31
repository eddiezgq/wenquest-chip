# -*- coding: utf-8 -*-
"""九组激励，和 tb/run.py 用的是同一套（model/encif.py），换成按引脚名写"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "model"))
import encif as E  # noqa: E402

PINS = ["enc_a", "enc_b", "enc_z", "sclk", "cs_n", "mosi", "rst_n"]


def cases():
    return {name: [{k: x >> i & 1 for i, k in enumerate(PINS)} for x in st.w] for name, st in E.cases().items()}
