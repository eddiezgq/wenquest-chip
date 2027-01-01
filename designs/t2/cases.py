# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'wait', 'clocks': 50}, {'op': 'turn', 'a': 'a0', 'b': 'b0', 'edges': 8, 'clocks': 20}, {'op': 'turn', 'a': 'a1', 'b': 'b1', 'edges': -4, 'clocks': 20}, {'op': 'wait', 'clocks': 50}, {'op': 'read', 'reg': 'COUNT0', 'expect': 8}, {'op': 'read', 'reg': 'COUNT1', 'expect': 16777212}, {'op': 'write', 'reg': 'CTRL', 'value': 1}, {'op': 'read', 'reg': 'COUNT0', 'expect': 0}, {'op': 'read', 'reg': 'COUNT1', 'expect': 16777212}, {'op': 'write', 'reg': 'CTRL', 'value': 2}, {'op': 'read', 'reg': 'COUNT1', 'expect': 0}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
