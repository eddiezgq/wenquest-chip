# -*- coding: utf-8 -*-
"""python -m wqchip.desktop [--work 文件夹] [--no-window]

起本机服务，打开自己的窗口（Edge 的应用窗口；没有 Edge 就用默认浏览器）。打印一行 JSON：{"url": …}，测试读它。
窗口关了、页面几分钟没来问，服务自己退；还有活在跑就等它跑完。"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

from . import core, service

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IDLE_S = 180


def default_work():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "WenQuestChip")


def speak_utf8():
    os.environ["PYTHONUTF8"], os.environ["PYTHONIOENCODING"] = "1", "utf-8"
    for s in (sys.stdout, sys.stderr):  # pythonw 没有接管道时是 None
        if s is not None:
            s.reconfigure(encoding="utf-8", errors="replace")


def own_tools():
    """安装包把 Icarus Verilog 放在 tools/iverilog：放到最前面，不用电脑上别的版本"""
    d = os.path.join(ROOT, "tools", "iverilog", "bin")
    if os.path.isdir(d):
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def quiet_children():
    """Windows 上不许叫起来的命令行程序弹黑窗口"""
    if os.name != "nt":
        return
    old = subprocess.Popen.__init__

    def init(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        old(self, *a, **k)

    subprocess.Popen.__init__ = init


def window(url, work):
    """自己的窗口，不带地址栏；用单独的浏览器资料夹，不碰用户的浏览器"""
    if os.name == "nt":
        spots = [os.path.join(os.environ.get(v, ""), "Microsoft", "Edge", "Application", "msedge.exe") for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        exe = next((p for p in spots if os.path.isfile(p)), None) or shutil.which("msedge")
        if exe:
            subprocess.Popen([exe, "--app=" + url, "--user-data-dir=" + os.path.join(work, "window"), "--no-first-run", "--no-default-browser-check",
                              "--window-size=1380,900"])  # fmt: skip
            return
    webbrowser.open(url)


def release():
    try:
        with open(os.path.join(ROOT, "RELEASE"), encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def main():
    speak_utf8()
    ap = argparse.ArgumentParser(prog="wqchip.desktop")
    ap.add_argument("--work", default=default_work())
    ap.add_argument("--no-window", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    own_tools()
    quiet_children()
    c = core.Core(a.work, release())
    srv, _, url = service.make_server(c)
    if sys.stdout is not None:
        print(json.dumps({"url": url}), flush=True)
    if not a.no_window:
        window(url, a.work)
        seen = [time.time()]
        handle = srv.finish_request

        def mark(*x):
            seen[0] = time.time()
            handle(*x)

        srv.finish_request = mark

        def idle():
            while time.time() - seen[0] < IDLE_S or c.jobs.busy():
                time.sleep(5)
            srv.shutdown()

        threading.Thread(target=idle, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
