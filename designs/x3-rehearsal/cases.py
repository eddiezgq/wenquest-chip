# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'write', 'reg': 'DUTY0', 'value': 60}, {'op': 'write', 'reg': 'CTRL', 'value': 1}, {'op': 'wait', 'clocks': 3000}, {'op': 'set', 'pins': {'fault': 1}}, {'op': 'wait', 'clocks': 50}, {'op': 'read', 'reg': 'STATE', 'expect': 1}, {'op': 'expect_pins', 'pins': {'ha': 0, 'la': 0}}, {'op': 'set', 'pins': {'fault': 0}}, {'op': 'wait', 'clocks': 50}, {'op': 'write', 'reg': 'CTRL', 'value': 3}, {'op': 'read', 'reg': 'STATE', 'expect': 0}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
