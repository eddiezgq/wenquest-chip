# -*- coding: utf-8 -*-
"""版图层：装、卸、跑、停。用假的 wsl.exe，真的在 layout-pack.yml 里验。"""

import errno
import hashlib
import json
import os
import shutil
import sys
import threading

import pytest

from wqchip import report
from wqchip.desktop import layer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(os.path.dirname(HERE), "designs", "wq-pwm3")


@pytest.fixture
def lay(tmp_path, monkeypatch):
    (tmp_path / "s").mkdir()
    monkeypatch.setenv("FAKE_WSL", str(tmp_path / "s"))
    monkeypatch.setenv("FAKE_RESULT", os.path.join(SAMPLE, "out"))
    pkg = tmp_path / "包.tar.gz"
    pkg.write_bytes(b"package")
    info = {"version": "t-1", "url": "", "size": 7, "sha256": hashlib.sha256(b"package").hexdigest(), "installed": 1}
    x = layer.Layer(str(tmp_path / "家 目录"), [sys.executable, os.path.join(HERE, "fake_wsl.py")], info)
    x.pkg, x.set = str(pkg), lambda m: monkeypatch.setenv("FAKE_MODE", m)
    x.chip = str(tmp_path / "芯 片" / "三相")
    shutil.copytree(SAMPLE, x.chip)
    return x


def names(lay):
    return lay._wsl("-l", "-q")[1].decode().split()


def test_install_and_remove_touch_only_ours(lay):
    assert lay.status()["state"] == "no_layer"
    lay.install(lay.pkg)
    assert lay.status() == {"state": "ready", "version": "t-1"} and names(lay) == ["Ubuntu", "wqchip"]
    assert os.path.exists(lay.pkg)  # 用户自己选的文件不删
    lay.info = dict(lay.info, version="t-2")
    assert lay.status()["state"] == "old"
    lay.remove()
    assert names(lay) == ["Ubuntu"]


def test_install_says_why_not(lay, monkeypatch):
    lay.set("none")
    assert lay.status()["state"] == "no_wsl"
    assert layer.Layer("x", "没有这个程序.exe", {}).status()["state"] == "no_wsl"
    lay.set("import_fails")
    with pytest.raises(layer.LayerError, match="虚拟化"):
        lay.install(lay.pkg)
    open(lay.pkg, "wb").write(b"changed")
    with pytest.raises(layer.LayerError, match="对不上"):
        lay.install(lay.pkg)
    open(lay.pkg, "wb").write(b"package")
    monkeypatch.setattr(layer.shutil, "disk_usage", lambda p: type("U", (), {"free": 5}))
    with pytest.raises(layer.LayerError, match="空间不够"):
        lay.install(lay.pkg)
    with pytest.raises(layer.LayerError, match="下载地址"):
        lay.install()


def test_run_gives_a_verdict(lay):
    with pytest.raises(layer.LayerError, match="先装"):
        lay.run(lay.chip)
    lay.install(lay.pkg)
    seen = []
    r = lay.run(lay.chip, lambda *a: seen.append(a))
    assert r["result"] == "pass" and len(r["items"]) == 19 and seen[-1][0] == "OpenROAD.CTS"
    job = os.path.join(os.environ["FAKE_WSL"], "job", "repo")
    sent = [os.path.relpath(os.path.join(d, f), job) for d, _, fs in os.walk(job) for f in fs]
    assert not [f for f in sent if "desktop" in f or os.sep + "out" + os.sep in f or f.endswith(".pyc")]
    assert b"\r" not in open(os.path.join(job, "layout", "run.sh"), "rb").read()


@pytest.mark.parametrize("mode, word", [("half", "density.json"), ("dead", "没有结果"), ("bad_exit", "退出码 3")])
def test_unfinished_run_is_never_a_pass(lay, mode, word):
    lay.install(lay.pkg)
    assert report.make(lay.chip)["result"] == "pass"  # 旧结果本来是通过
    lay.set(mode)
    with pytest.raises(layer.LayerError, match=word):
        lay.run(lay.chip)
    r = report.make(lay.chip)
    assert r["result"] == "unknown" and not os.path.exists(os.path.join(lay.chip, "out", ".new"))
    lay.set("good")
    assert lay.run(lay.chip)["result"] == "pass"


def test_stop_halfway(lay):
    lay.install(lay.pkg)
    lay.set("slow")
    stop = threading.Event()
    threading.Timer(1, stop.set).start()
    with pytest.raises(layer.Cancelled):
        lay.run(lay.chip, stop=stop)
    assert report.make(lay.chip)["result"] == "unknown"


def test_changed_while_running_does_not_count(lay):
    lay.install(lay.pkg)

    def touch(*_):
        with open(os.path.join(lay.chip, "rtl", "wq_pwm3.v"), "a") as f:
            f.write("// 改了\n")

    with pytest.raises(layer.LayerError, match="改过"):
        lay.run(lay.chip, touch)
    assert report.make(lay.chip)["result"] == "unknown"


def test_download_goes_on_where_it_stopped(lay, tmp_path, monkeypatch):
    lay.info = dict(lay.info, url="https://example.invalid/x")
    os.makedirs(lay.home)
    part = os.path.join(lay.home, "layer-t-1.part")
    open(part, "wb").write(b"pack")
    asked = []

    class R:
        status, data = 206, [b"age", b""]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def read(self, n):
            return self.data.pop(0)

    monkeypatch.setattr(layer.urllib.request, "urlopen", lambda q, timeout: asked.append(q.headers) or R())
    lay.install()
    assert asked[0]["Range"] == "bytes=4-" and lay.status()["state"] == "ready" and not os.path.exists(part)
    assert json.dumps(lay.info)


def test_disk_full_is_said_and_never_a_pass(lay, monkeypatch):
    """存结果时磁盘满了：说清楚是磁盘，不说“流程停了”；判未知，不留半成品"""
    lay.install(lay.pkg)

    def no_room(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr(layer.tarfile.TarFile, "extractall", no_room)
        with pytest.raises(layer.LayerError, match="磁盘满了"):
            lay.run(lay.chip)
    assert report.make(lay.chip)["result"] == "unknown" and not os.path.exists(os.path.join(lay.chip, "out", ".new"))
    assert lay.run(lay.chip)["result"] == "pass"


def test_computer_without_wsl_is_told_at_once(lay, monkeypatch):
    """没装 WSL 的 Windows 11，自带的 wsl.exe 会干等 60 秒“按任意键安装”：软件一打开就卡一分钟（2027-01-01 虚拟机里查出来的）。不许叫它"""
    monkeypatch.setattr(lay, "_wsl", lambda *a, **k: pytest.fail("叫了 wsl.exe"))
    lay.has = lambda: (False, False)
    assert lay.status()["state"] == "no_wsl"
    lay.remove()
    with pytest.raises(layer.LayerError, match="先打开 WSL2"):
        lay.install(lay.pkg)
    with pytest.raises(layer.LayerError, match="先打开 WSL2"):
        lay.run(lay.chip)


def test_restart_is_asked_for_until_it_happens(lay, monkeypatch):
    lay.has = lambda: (True, False)
    assert lay.status()["state"] == "no_wsl"  # 装了 WSL、没开虚拟机平台：还是给“打开”按钮
    ok = type("R", (), {"returncode": 0})
    monkeypatch.setattr(layer.subprocess, "run", lambda *a, **k: ok)
    lay.enable()
    assert lay.status()["state"] == "restart"
    with pytest.raises(layer.LayerError, match="重启电脑"):
        lay.install(lay.pkg)
    monkeypatch.setattr(layer.time, "monotonic", lambda: -5.0)  # 重启过了，还是不能用
    assert lay.status()["state"] == "no_wsl"
    lay.has = lambda: (False, False)
    with pytest.raises(layer.LayerError, match="没装上"):
        lay.enable()


@pytest.mark.parametrize("out, err", [
    (b"", b"wsl: Failed to detect nested virtualization support, error: ERROR_INVALID_HANDLE"),  # 关了虚拟化的 Windows 11 虚拟机里原样抄的
    (b"Error code: Wsl/Service/RegisterDistro/CreateVm/HCS/HCS_E_HYPERV_NOT_INSTALLED", b"wsl: something"),
])  # fmt: skip
def test_virtualization_off_is_said_plainly(lay, monkeypatch, out, err):
    """重启以后还是不行，是电脑的虚拟化没打开：先前只甩出一句英文报错"""
    real = lay._wsl
    monkeypatch.setattr(lay, "_wsl", lambda *a, **k: (1, out, err) if a[0] == "--import" else real(*a, **k))
    with pytest.raises(layer.LayerError, match="虚拟化没有打开.*BIOS"):
        lay.install(lay.pkg)
