# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'encoder', 'block': 'ssi', 'value': 1193046}, {'op': 'wait', 'clocks': 12000}, {'op': 'read', 'reg': 'POSITION', 'expect': 1193046}, {'op': 'encoder', 'block': 'ssi', 'value': 11259375}, {'op': 'wait', 'clocks': 12000}, {'op': 'read', 'reg': 'POSITION', 'expect': 11259375}, {'op': 'encoder', 'block': 'ssi', 'value': 16777215}, {'op': 'wait', 'clocks': 12000}, {'op': 'read', 'reg': 'POSITION', 'expect': 16777215}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
