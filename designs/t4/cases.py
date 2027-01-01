# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'pulses', 'pin': 'pulse0', 'count': 3, 'high': 100, 'low': 100}, {'op': 'pulses', 'pin': 'pulse1', 'count': 3, 'high': 150, 'low': 150}, {'op': 'wait', 'clocks': 250000}, {'op': 'wait', 'clocks': 300000}, {'op': 'expect_bytes', 'block': 'ser', 'bytes': [165, 0, 0, 200, 0, 1, 44, 245]}, {'op': 'pulses', 'pin': 'pulse0', 'count': 3, 'high': 500, 'low': 500}, {'op': 'pulses', 'pin': 'pulse1', 'count': 3, 'high': 400, 'low': 400}, {'op': 'wait', 'clocks': 400000}, {'op': 'expect_bytes', 'block': 'ser', 'bytes': [165, 0, 0, 200, 0, 1, 44, 245]}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
