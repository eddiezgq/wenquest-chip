# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'pulses', 'pin': 'pulse_a', 'count': 5, 'high': 500, 'low': 500}, {'op': 'pulses', 'pin': 'pulse_b', 'count': 5, 'high': 1000, 'low': 1000}, {'op': 'wait', 'clocks': 300000}, {'op': 'wait', 'clocks': 230000}, {'op': 'expect_bytes', 'block': 'uart', 'bytes': [165, 0, 3, 232, 0, 7, 208, 194]}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
