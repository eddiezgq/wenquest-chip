# -*- coding: utf-8 -*-
"""另两颗样板芯片：和手算的结果对账，不只是代码和参考模型互相一致"""

import importlib.util
import os

import pytest

from wqchip import simulate, tools
from wqchip.chip import Chip
from wqchip.schema import design as D
from wqchip.stim import spi_values

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "designs")
PWM, SENS = os.path.join(ROOT, "wq-pwm3"), os.path.join(ROOT, "wq-sens")
sim = pytest.mark.skipif(not tools.have("iverilog"), reason="没装 Icarus Verilog")


def load(root):
    spec = importlib.util.spec_from_file_location("cases_" + os.path.basename(root).replace("-", "_"), os.path.join(root, "cases.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def pwm():
    chip = Chip(D.load(PWM))
    return {k: (b, chip.run(b.w)) for k, b in load(PWM).benches().items()}


def runs(outs, pin):
    """高电平一段段多长（去掉头尾不完整的）"""
    v, res, n = [x[pin] for x in outs], [], 0
    for x in v:
        if x:
            n += 1
        elif n:
            res.append(n)
            n = 0
    return res


@sim
@pytest.mark.parametrize("root", [PWM, SENS], ids=os.path.basename)
def test_code_matches_model(root):
    r = simulate.run(root)
    assert r["pass"] and len(r["cases"]) >= 3


def test_pwm_times_by_hand(pwm):
    """top=40，一圈 80 拍；占空比 d 的上管该开 2d−1 拍，扣掉一个死区 5 拍；下管开剩下的，也扣 5 拍"""
    outs = pwm["三相波形"][1][-400:]
    for hi, lo, d in (("ah", "al", 20), ("bh", "bl", 10), ("ch", "cl", 30)):
        assert set(runs(outs, hi)[1:]) == {2 * d - 1 - 5}
        assert set(runs(outs, lo)[1:]) == {80 - (2 * d - 1) - 5}


def test_pwm_pairs_never_overlap(pwm):
    for _, outs in pwm.values():
        assert not any(o[p + "h"] and o[p + "l"] for o in outs for p in "abc")


def test_pwm_registers_and_lockout_by_hand(pwm):
    assert spi_values(*pwm["复位值"]) == [0x5057, 0, 0, 1000, 50, 0, 0, 0, 4, 0, 0, 0, 0]
    bench, outs = pwm["故障封锁"]
    # 封锁标志 1；记着的中断 3（周期、封锁都记，周期那路没开所以不出声）；故障还在清不掉；故障没了才清掉；清掉封锁中断后剩周期那个
    assert spi_values(bench, outs) == [1, 3, 1, 0, 1]
    low = [k for k, w in enumerate(bench.w) if not w["fault_n"]]
    starts = [k for k in low if bench.w[k - 1]["fault_n"]]
    quiet = [k for k, o in enumerate(outs) if not any(o[p] for p in ("ah", "al", "bh", "bl", "ch", "cl"))]
    assert not set(range(starts[0], starts[0] + 60)) <= set(quiet)  # 3 拍的干扰：照常转
    # 5 拍的故障：两级同步 2 拍、连续 5 拍（第 5 拍认定）、下一拍关：从拉低起第 7 拍输出全关，一直关着
    assert set(range(starts[1] + 7, starts[1] + 60)) <= set(quiet)


def test_sensor_frames_by_hand():
    """从串口线上按 50 拍一位读字节：帧头、角度、周期、校验和都对"""
    m, chip = load(SENS), Chip(D.load(SENS))
    for name, words in m.cases().items():
        angles, period = m.CASES[name]
        outs = chip.run(words)
        tx, k, got = [o["tx"] for o in outs], 0, []
        while k < len(tx) - 500:
            if tx[k] == 0:
                got.append(sum(tx[k + 75 + 50 * j] << j for j in range(8)))
                assert tx[k + 25] == 0 and tx[k + 475] == 1
                k += 480
            else:
                k += 1
        frames = [got[i : i + 7] for i in range(0, len(got), 7)]
        assert len(frames) == len(angles)
        for f, angle in zip(frames[1:], angles[1:], strict=True):
            data = [angle >> 8, angle & 255, 0, period >> 8, period & 255]
            assert f == [0xA5] + data + [sum(data) & 255], name
        assert not any(o["missed"] for o in outs)
