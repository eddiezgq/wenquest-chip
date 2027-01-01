# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'expect_pins', 'pins': {'irq_n': 1}}, {'op': 'write', 'reg': 'COUNT', 'value': 3}, {'op': 'write', 'reg': 'HIGH', 'value': 200}, {'op': 'write', 'reg': 'LOW', 'value': 300}, {'op': 'write', 'reg': 'DIR', 'value': 1}, {'op': 'write', 'reg': 'START', 'value': 1}, {'op': 'read', 'reg': 'STATUS', 'expect': 1}, {'op': 'wait', 'clocks': 3000}, {'op': 'expect_pulses', 'pin': 'step', 'count': 3}, {'op': 'expect_pins', 'pins': {'dir': 1, 'irq_n': 0}}, {'op': 'read', 'reg': 'STATUS', 'expect': 2}, {'op': 'write', 'reg': 'STATUS', 'value': 256}, {'op': 'read', 'reg': 'STATUS', 'expect': 0}, {'op': 'expect_pins', 'pins': {'irq_n': 1}}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
