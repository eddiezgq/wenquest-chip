# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'write', 'reg': 'COUNT', 'value': 49995}, {'op': 'turn', 'a': 'a', 'b': 'b', 'edges': 4, 'clocks': 40}, {'op': 'expect_pins', 'pins': {'irq': 0}}, {'op': 'turn', 'a': 'a', 'b': 'b', 'edges': 1, 'clocks': 40}, {'op': 'expect_pins', 'pins': {'irq': 1}}, {'op': 'read', 'reg': 'COUNT', 'expect': 50000}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
