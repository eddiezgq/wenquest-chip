# -*- coding: utf-8 -*-
import os

from wqchip import handbook


def test_handbook_is_current():
    """块的说明、端口、检查记录变了，手册要跟着重新生成：python -m wqchip.handbook"""
    want = handbook.pages()
    assert sorted(os.listdir(handbook.HERE)) == sorted(want)
    for n, text in want.items():
        with open(os.path.join(handbook.HERE, n), encoding="utf-8") as f:
            assert f.read() == text, n
