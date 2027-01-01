# -*- coding: utf-8 -*-
"""用例：AI 交单子时附的演示，走过的每一拍照原样重放；后面接一段乱给的输入。由程序写出，不要手改。"""

import os

from wqchip.ai import loop
from wqchip.chip import Chip
from wqchip.schema import design as D

STEPS = [{'op': 'write', 'reg': 'DEAD', 'value': 10}, {'op': 'write', 'reg': 'TOP', 'value': 100}, {'op': 'write', 'reg': 'DUTY', 'value': 0}, {'op': 'write', 'reg': 'CTRL', 'value': 1}, {'op': 'wait', 'clocks': 1000}, {'op': 'expect_pins', 'pins': {'pwm_hi': 0, 'pwm_lo': 1}}, {'op': 'write', 'reg': 'DUTY', 'value': 200}, {'op': 'wait', 'clocks': 1000}, {'op': 'expect_pins', 'pins': {'pwm_hi': 1, 'pwm_lo': 0}}, {'op': 'set', 'pins': {'fault': 1}}, {'op': 'wait', 'clocks': 30}, {'op': 'expect_pins', 'pins': {'pwm_hi': 0, 'pwm_lo': 0}}, {'op': 'read', 'reg': 'STATUS', 'expect': 1}, {'op': 'set', 'pins': {'fault': 0}}, {'op': 'wait', 'clocks': 30}, {'op': 'read', 'reg': 'STATUS', 'expect': 1}, {'op': 'expect_pins', 'pins': {'pwm_hi': 0, 'pwm_lo': 0}}, {'op': 'write', 'reg': 'CTRL', 'value': 3}, {'op': 'wait', 'clocks': 1000}, {'op': 'read', 'reg': 'STATUS', 'expect': 0}, {'op': 'expect_pins', 'pins': {'pwm_hi': 1, 'pwm_lo': 0}}]


def cases():
    return loop.replay_cases(Chip(D.load(os.path.dirname(os.path.abspath(__file__)))), STEPS)
