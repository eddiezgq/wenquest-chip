# -*- coding: utf-8 -*-
"""版图层在真 Windows 上的验收：用桌面版自己的代码装、跑、停、卸。用法：accept.py 包 清单 工作文件夹"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from wqchip import report  # noqa: E402
from wqchip.desktop import layer  # noqa: E402


def names():
    r = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, env=dict(os.environ, WSL_UTF8="1"))
    return sorted(r.stdout.decode("utf-8", "replace").replace("\0", "").split())


def main(pkg, info, work):
    x = layer.Layer(os.path.join(work, "层"), info=layer.manifest(info))
    print("一开始", x.status())
    # 别人的 Linux 系统：装卸前后都得在
    os.makedirs(work, exist_ok=True)
    mini = os.path.join(work, "mini.tar")
    shutil.copy(pkg, mini)  # 随便导入一个当“用户自己的”
    subprocess.run(["wsl.exe", "--import", "someone-else", os.path.join(work, "其他"), mini, "--version", "2"], check=True, stdout=subprocess.DEVNULL)
    os.remove(mini)
    t = time.time()
    x.install(pkg)
    print("装好，{:.0f} 秒".format(time.time() - t), x.status(), names())
    ok = True
    for n in ("wq-encif", "wq-pwm3", "wq-sens"):
        src, dst = os.path.join(ROOT, "designs", n), os.path.join(work, "芯片", n)
        shutil.copytree(src, dst)
        t = time.time()
        r = x.run(dst, lambda *_: None)
        same = all(open(os.path.join(d, "out", "layout", f), "rb").read().replace(b"\r\n", b"\n") == want for d, f, want in [
            (dst, f, open(os.path.join(src, "out", "layout", f), "rb").read().replace(b"\r\n", b"\n"))
            for f in os.listdir(os.path.join(src, "out", "layout")) if f.endswith(".nl.v")])
        passed = sum(i["result"] == "pass" for i in r["items"])
        print("{}  {:.0f} 秒  {}/{}  {}  网表{}".format(n, time.time() - t, passed, len(r["items"]), r["verdict"]["zh"], "一字不差" if same else "不一样"), flush=True)
        ok = ok and same and r["result"] == "pass"
    # 中途停：旧结果作废、判未知，不留半成品
    stop = threading.Event()
    threading.Timer(40, stop.set).start()
    try:
        x.run(dst, lambda *_: None, stop)
        ok = False
        print("该停没停")
    except layer.Cancelled as e:
        r = report.make(dst)
        print("中途停：", e, r["result"], os.path.exists(os.path.join(dst, "out", ".new")))
        ok = ok and r["result"] == "unknown"
    x.remove()
    print("卸了以后", x.status()["state"], names())
    ok = ok and names() == ["someone-else"] and x.status()["state"] == "no_layer"
    print(json.dumps({"ok": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
