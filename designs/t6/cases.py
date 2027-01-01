# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'set', 'pins': {'enc_a': 0, 'enc_b': 0}}, {'op': 'wait', 'clocks': 40}, {'op': 'turn', 'a': 'enc_a', 'b': 'enc_b', 'edges': 8, 'clocks': 20}, {'op': 'wait', 'clocks': 30}, {'op': 'read', 'reg': 'COUNT', 'expect': 4}, {'op': 'turn', 'a': 'enc_a', 'b': 'enc_b', 'edges': -16, 'clocks': 20}, {'op': 'wait', 'clocks': 30}, {'op': 'read', 'reg': 'COUNT', 'expect': 0}, {'op': 'expect_pins', 'pins': {'irq_n': 1}}, {'op': 'set', 'pins': {'enc_a': 1, 'enc_b': 1}}, {'op': 'wait', 'clocks': 30}, {'op': 'expect_pins', 'pins': {'irq_n': 0}}, {'op': 'read', 'reg': 'STATUS', 'expect': 1}, {'op': 'read', 'reg': 'COUNT', 'expect': 0}, {'op': 'write', 'reg': 'STATUS', 'value': 256}, {'op': 'wait', 'clocks': 10}, {'op': 'read', 'reg': 'STATUS', 'expect': 0}, {'op': 'expect_pins', 'pins': {'irq_n': 1}}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
