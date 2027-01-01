# -*- coding: utf-8 -*-
"""安装包收了什么"""

import os
import subprocess
import sys

import pytest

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


def test_cn_never_ships_the_other_name(tmp_path):
    with pytest.raises(SystemExit, match="国内版"):  # 例子还没有用 DeepSeek 重录：宁可不出包
        bundle.main(str(tmp_path / "cn"), "0.1.0", "cn")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.py").write_text("# Claude")
    assert bundle.scan(str(tmp_path / "x")) == ["a.py"]
