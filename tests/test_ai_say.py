# -*- coding: utf-8 -*-
import os

import pytest
import yaml

from wqchip.ai import say

with open(os.path.join(os.path.dirname(say.__file__), "guide.yaml"), encoding="utf-8") as _f:
    G = yaml.safe_load(_f)


def keys(text, types=()):
    return [r["key"] for r in say.unsaid(text, G["ask"], types)]


def test_numbers_in_words_and_digits():
    assert {0x40, 24, 115200, 1000, 0.5} <= say.numbers("地址 0x40，24 位，115200，1,000 次，0.5 us")
    assert {10000} <= say.numbers("每秒 1 万次") and {24} <= say.numbers("二十四位") and {2} <= say.numbers("两路")
    assert {2, 3} <= say.numbers("Dual channel, three phase")
    assert 12345678 not in say.numbers("12 位")


def test_quotes_ignore_spaces_and_width():
    assert say.quoted("50MHz", "时钟 50 MHz，SPI") and say.quoted("（可设）", "死区(可设)")
    assert not say.quoted("60 MHz", "时钟 50 MHz") and not say.quoted("", "x")


@pytest.mark.parametrize("how, quote, value", [("clk/115200", "115200", 434), ("clk*10e-3", "每 10 毫秒", 500000), ("clk/2/500e3", "500 kHz", 50),
                                               ("clk/1e6", "1 Mbit/s", 50), ("clk/10000", "每秒 1 万次", 5000), ("clk*0.2e-6-1", "0.2 us", 9)])  # fmt: skip
def test_worked_numbers(how, quote, value):
    got, why = say.worked(how, quote, 50e6)
    assert why is None and say.near(value, got) and not say.near(value + 2, got)


@pytest.mark.parametrize("how, quote", [("clk/9600", "115200"), ("434", "115200"), ("__import__('os')", "1"), ("clk**2", "2"), ("clk/0", "0 位"),
                                        ("clk if 1 else 2", "1"), ("(", "1"), ("True", "1")])  # fmt: skip
def test_made_up_or_odd_sums_are_refused(how, quote):
    assert say.worked(how, quote, 50e6)[0] is None


@pytest.mark.parametrize(
    "text, want",
    [
        ("做个三相 PWM 芯片，SPI 设占空比", ["dead_time", "fault"]),
        ("编码器计数芯片，单片机来读", ["interface", "count_bits"]),
        ("Serial chip that reports the motor speed", ["baud", "speed_signal"]),
        ("I2C 计数器", ["count_bits", "i2c_address"]),
        ("SSI 编码器转串口 115200", ["ssi_bits"]),
        ("单轴步进控制，SPI", []),
        ("十六位计数器，SPI", []),
    ],
)
def test_what_must_be_asked(text, want):
    assert keys(text) == want


def test_blocks_used_also_bring_questions():
    assert keys("两个输出一开一关，SPI", ["pwm_center"]) == ["dead_time", "fault"]


@pytest.mark.parametrize("text, n", [("内部带 16 位模数转换", 1), ("接外部 ADC 的数据，SPI", 0), ("200 MHz 的 PWM", 1), ("时钟 50 MHz", 0), ("带 32 KB 内存、能跑 C 程序", 2),
                                     ("1.2 GHz", 1), ("不要处理器，SPI", 0), ("接 100 kHz 脉冲，32 kbit/s", 0), ("USB 转串口", 1), ("RAM 64 KB CPU", 2)])  # fmt: skip
def test_plainly_impossible(text, n):
    assert len(say.beyond(text, G)) == n, say.beyond(text, G)


def test_every_clause_must_be_mentioned():
    text = "单相半桥 PWM，SPI 模式 3，死区可设，一路故障输入。Counts, stops at the ends and tells."
    left = say.uncovered(text, ["单相半桥 PWM", "SPI 模式 3", "故障输入", "Counts", "stops at the ends"])
    assert "死区可设" in left and any("tells" in x for x in left) and len(left) == 2
