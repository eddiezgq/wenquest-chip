# -*- coding: utf-8 -*-
"""安装包收了什么"""

import json
import os
import subprocess
import sys

import pytest

from wqchip.ai import loop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "installer"))
import bundle  # noqa: E402


def test_bundle_runs_by_itself(tmp_path):
    out = str(tmp_path / "包 裹")
    bundle.main(out, "0.1.0")
    code = ("from wqchip.desktop import core,__main__ as m; c=core.Core(r'{}', m.release()); s=c.state();"
            "assert s['version']=='0.1.0' and len(s['chips'])==3 and all(x['result']=='pass' for x in s['chips']), s;"
            "assert len(c.chip('sample:wq-sens')['pictures'])==8 and len(c.examples())==5; print('ok')").format(tmp_path / "work")  # fmt: skip
    env = dict(os.environ, PYTHONPATH=out, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path), env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.stdout.strip() == "ok", r.stderr[-800:]


def test_cn_never_ships_the_other_name(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, "CN_EXAMPLES", str(tmp_path / "空"))
    with pytest.raises(SystemExit, match="国内版"):  # 少了 DeepSeek 自己答的例子：宁可不出包
        bundle.main(str(tmp_path / "cn"), "0.1.0", "cn")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.py").write_text("# Claude")
    assert bundle.scan(str(tmp_path / "x")) == ["a.py"]


def test_cn_examples_are_deepseeks_own_and_still_pass():
    """国内版的例子由 DeepSeek 自己答；今天的检查重放一遍，结局和录的时候一样"""
    here, there = bundle.CN_EXAMPLES, os.path.join(ROOT, "wqchip", "desktop", "examples")
    assert sorted(os.listdir(here)) == sorted(os.listdir(there))
    for n in os.listdir(here):
        with open(os.path.join(here, n), encoding="utf-8") as f:
            rec = json.load(f)
        with open(os.path.join(there, n), encoding="utf-8") as f:
            assert json.load(f)["requirement"] == rec["requirement"]
        assert rec["by"].startswith("deepseek") and not bundle.NOT_IN_CN.search(json.dumps(rec))
        assert loop.run(rec["requirement"], loop.Replay(rec))["status"] == rec["status"]


def test_cn_bundle_has_no_other_names(tmp_path):
    bundle.main(str(tmp_path / "cn"), "0.1.0", "cn")  # 里面会扫一遍，有别家的名字就报错
    assert bundle.scan(str(tmp_path / "cn")) == []
