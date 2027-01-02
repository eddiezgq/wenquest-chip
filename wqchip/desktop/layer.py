# -*- coding: utf-8 -*-
"""版图层：装在 Windows 的 WSL2 里的一个专用小系统（名字 wqchip），里面是出版图的开源工具（X4 细则 D3–D5）。

只动自己这一个系统，用户别的 Linux 系统一个不碰。文件用管道送进去、拿出来，不走盘符，文件夹名带中文、空格都一样。
结果先放临时文件夹，齐了才换上；中途停、断电、出错都不会留下半成品当成品。"""

import errno
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.request

from .. import inputs, report
from ..schema import design as D

NAME = "wqchip"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(ROOT, "wqchip", "data", "layer.json")  # {version, url, sha256, size, installed}
NEED = ("layout/result.json", "layout/metrics.json", "layout/density.json", "gate/summary.json")
NOT_YET = {"no_wsl": "先打开 WSL2", "restart": "WSL2 打开了，重启电脑以后才能用", "no_layer": "先装版图层", "old": "版图层旧了，先更新"}
STEPS = 79  # 一次完整流程大约几步，只用来估进度
TEXT = (".py", ".sh", ".v", ".json", ".yaml", ".sdc", ".md", ".txt")


class LayerError(RuntimeError):
    pass


class Cancelled(LayerError):
    pass


def full(e):
    """磁盘写满了？"""
    return isinstance(e, OSError) and e.errno == errno.ENOSPC


FULL = "磁盘满了，没有存下。腾出空间再来一次"


def manifest(path=MANIFEST):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def digest(path, tell=None):
    h, done, total = hashlib.sha256(), 0, os.path.getsize(path) or 1
    with open(path, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
            done += len(b)
            if tell:
                tell(done / total)
    return h.hexdigest()


def pack(root, name):
    """要送进去的：程序、版图脚本、这颗芯片的源头。换行统一成 LF"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:

        def add(path, arc):
            with open(path, "rb") as f:
                b = f.read()
            if path.endswith(TEXT):
                b = b.replace(b"\r\n", b"\n")
            i = tarfile.TarInfo(arc)
            i.size, i.mode, i.mtime = len(b), 0o644, 0
            t.addfile(i, io.BytesIO(b))

        for top, base, arc in ((os.path.join(ROOT, "wqchip"), ROOT, "repo"), (os.path.join(ROOT, "layout"), ROOT, "repo"),
                               (root, root, "repo/designs/" + name)):  # fmt: skip
            for d, subs, fs in os.walk(top):
                subs[:] = [s for s in subs if s not in ("__pycache__", "package", "desktop") and not (top == root and s in ("out", "ai"))]
                for f in fs:
                    p = os.path.join(d, f)
                    if not f.endswith(".pyc"):
                        add(p, arc + "/" + os.path.relpath(p, base).replace(os.sep, "/"))
    return buf.getvalue()


def windows_has():
    """→ (WSL 装了没有, 虚拟机平台能不能用)。只看文件和注册表，不叫 wsl.exe：
    没装 WSL 的 Windows 11 上，自带的 wsl.exe 会问“按任意键安装”，干等 60 秒"""
    import winreg

    def key(path, name=None):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                return winreg.QueryValueEx(k, name)[0] if name else True
        except OSError:
            return None

    spots = [key(r"SOFTWARE\Microsoft\Windows\CurrentVersion\Lxss\MSI", "InstallLocation"), os.path.join(os.environ.get("ProgramFiles", ""), "WSL")]
    return any(s and os.path.isfile(os.path.join(s, "wsl.exe")) for s in spots), bool(key(r"SYSTEM\CurrentControlSet\Services\vmcompute"))


class Layer:
    def __init__(self, home, exe="wsl.exe", info=None):
        self.home, self.exe, self.info = home, [exe] if isinstance(exe, str) else list(exe), info if info is not None else manifest()
        self.has = windows_has if os.name == "nt" and exe == "wsl.exe" else lambda: (True, True)

    # ---------------------------------------------------------------- 叫 wsl
    def _wsl(self, *args, data=None, timeout=60):
        """→ (退出码, 输出, 错误)。没有 wsl.exe 时退出码是 None"""
        try:
            r = subprocess.run([*self.exe, *args], input=data, capture_output=True, timeout=timeout, env=dict(os.environ, WSL_UTF8="1"))
        except (FileNotFoundError, OSError):
            return None, b"", b""
        except subprocess.TimeoutExpired:
            return -1, b"", b"timeout"
        return r.returncode, r.stdout, r.stderr

    def _sh(self, cmd, data=None, timeout=60):
        return self._wsl("-d", NAME, "--", "bash", "-c", cmd, data=data, timeout=timeout)

    def status(self):
        """→ {state, version}。state：no_wsl 要先打开 WSL2；restart 打开了，还差重启；no_layer 没装；old 版本旧了；ready 能用"""
        wsl, vm = self.has()
        if not (wsl and vm):
            return {"state": "restart" if wsl and self._waiting() else "no_wsl", "version": None}
        code, _, _ = self._wsl("--version", timeout=20)
        if code != 0:
            return {"state": "no_wsl", "version": None}
        code, out, _ = self._wsl("-l", "-q")
        names = out.decode("utf-8", "replace").replace("\0", "").split() if code == 0 else []
        if NAME not in names:
            return {"state": "no_layer", "version": None}
        code, out, _ = self._sh("cat /etc/wq-layer")
        have = out.decode("utf-8", "replace").strip() if code == 0 else ""
        if not have:
            return {"state": "no_layer", "version": None}  # 装到一半的
        want = (self.info or {}).get("version")
        return {"state": "ready" if want in (None, have) else "old", "version": have}

    # ---------------------------------------------------------------- 装、卸
    def enable(self):
        """打开 WSL2。会弹出 Windows 的管理员确认，由用户自己点"""
        cmd = "Start-Process wsl.exe -ArgumentList '--install','--no-distribution' -Verb RunAs -Wait"
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", cmd], capture_output=True)
        if r.returncode:
            raise LayerError("没有打开 WSL2：管理员确认没有通过，或者这台电脑不许开")
        if not self.has()[0]:
            raise LayerError("WSL2 没装上，下载没成功。看看网络，再点一次；还不行，可能是下载服务器忙，过一小时再试")
        os.makedirs(self.home, exist_ok=True)
        with open(os.path.join(self.home, "enabled"), "w") as f:
            f.write(str(time.time()))

    def _waiting(self):
        """打开 WSL2 以后还没重启过？"""
        try:
            with open(os.path.join(self.home, "enabled")) as f:
                return float(f.read()) > time.time() - time.monotonic()  # Windows 上 monotonic 从开机算起
        except (OSError, ValueError):
            return False

    def download(self, tell=lambda *_: None, stop=None):
        """下载，断了接着下 → 文件路径"""
        m = self.info
        if not m or not m.get("url"):
            raise LayerError("这一版还没有登记版图层的下载地址，请选本机的安装文件")
        os.makedirs(self.home, exist_ok=True)
        path = os.path.join(self.home, "layer-{}.part".format(m["version"]))
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if have < m["size"]:
            q = urllib.request.Request(m["url"], headers={"Range": "bytes={}-".format(have)} if have else {})
            try:
                with urllib.request.urlopen(q, timeout=60) as r, open(path, "ab" if have and r.status == 206 else "wb") as f:
                    have = f.tell()
                    while b := r.read(1 << 20):
                        if stop and stop.is_set():
                            raise Cancelled("停下了，下次接着下")
                        f.write(b)
                        have += len(b)
                        tell("下载", have / m["size"])
            except (OSError, ValueError) as e:
                raise LayerError("下载断了，再点一次会接着下（{}）".format(type(e).__name__)) from None
        return path

    def install(self, path=None, tell=lambda *_: None, stop=None):
        m = self.info
        if not m:
            raise LayerError("缺版图层的清单")
        if not all(self.has()):
            raise LayerError(NOT_YET[self.status()["state"]])
        own = path is None
        path = path or self.download(tell, stop)
        if digest(path, lambda x: tell("核对", x)) != m["sha256"]:
            if own:
                os.remove(path)
            raise LayerError("安装文件和清单对不上，没有装。重新下载一次")
        need = m.get("installed", 3 << 30) + (1 << 30)
        os.makedirs(self.home, exist_ok=True)
        if shutil.disk_usage(self.home).free < need:
            raise LayerError("磁盘空间不够：要 {:.0f} GB".format(need / (1 << 30)))
        if stop and stop.is_set():
            raise Cancelled("停下了")
        tell("安装", 0)
        self.remove()
        code, out, err = self._wsl("--import", NAME, os.path.join(self.home, "layer"), path, "--version", "2", timeout=1800)
        if code != 0:
            why = "\n".join(x.decode("utf-8", "replace").replace("\0", "").strip() for x in (err, out) if x).strip()[-600:]  # 原因有时写在 out 里
            if re.search("(?i)HYPERV_NOT_INSTALLED|0x80370102|HYPERVISOR|VirtualMachinePlatform|BIOS|virtuali[sz]ation", why):
                raise LayerError("这台电脑的虚拟化没有打开。先重启一次；还不行，就到 BIOS 设置里打开虚拟化（见帮助）\n" + why)
            raise LayerError("没装上：" + why)
        if self.status()["state"] != "ready":
            raise LayerError("装上了，但里面的版本不对")
        if own:
            os.remove(path)
        tell("安装", 1)

    def remove(self):
        """只删自己这一个"""
        if not self.has()[0]:
            return
        code, out, _ = self._wsl("-l", "-q")
        if code == 0 and NAME in out.decode("utf-8", "replace").replace("\0", "").split():
            self._wsl("--unregister", NAME, timeout=300)

    def stop(self):
        self._wsl("--terminate", NAME, timeout=60)

    # ---------------------------------------------------------------- 出版图
    def run(self, root, tell=lambda *_: None, stop=None, limit=3600):
        """给 root 这颗芯片出版图 → 判定（report.make 的结果）"""
        state = self.status()["state"]
        if state != "ready":
            raise LayerError(NOT_YET[state])
        design = D.load(root)
        name, kinds = design["name"], ("gate_sim", "layout")
        before = {k: inputs.now(root, design, k) for k in kinds}
        if None in before.values():
            raise LayerError("这颗芯片的文件不全")
        self._forget(root)  # 旧结果先作废：这一遍没跑完以前都算未知
        self.stop()  # 上次软件被强关的话，那一遍可能还在里面跑，会和这一遍写同一个文件夹
        code, _, err = self._sh("rm -rf /root/job /root/out && mkdir -p /root/job /root/out && tar -xz -C /root/job", pack(root, name), 120)
        if code != 0:
            raise LayerError("文件送不进版图层：" + err.decode("utf-8", "replace")[-300:])
        cmd = "set -a; . /etc/wq-env.sh; WQ_CHECK=0; WQ_TRANSISTOR=0; set +a; "
        cmd += "bash /root/job/repo/layout/run.sh /root/job/repo {} /root/out > /root/run.txt 2>&1"
        done = {}

        def work():
            done["code"] = self._sh(cmd.format(name), timeout=limit)[0]

        t, t0 = threading.Thread(target=work, daemon=True), time.time()
        t.start()
        while t.is_alive():
            t.join(3)
            if stop and stop.is_set():
                self.stop()
                t.join(60)
                raise Cancelled("停下了，这次不算")
            _, out, _ = self._sh("grep -o \"Running '[A-Za-z.]*'\" /root/out/librelane.log | tail -200", timeout=30)
            ran = re.findall(r"Running '([A-Za-z.]+)'", out.decode("utf-8", "replace"))
            tell(ran[-1] if ran else "准备", min(0.97, len(ran) / STEPS), int(time.time() - t0))
        if done["code"] == -1:
            self.stop()
            raise LayerError("超过 {} 分钟还没跑完，停下了".format(limit // 60))
        return self._take(root, design, kinds, before, done["code"])

    def log(self):
        code, out, _ = self._sh("tail -c 6000 /root/run.txt")
        return out.decode("utf-8", "replace") if code == 0 else ""

    @staticmethod
    def _forget(root):
        path = os.path.join(root, inputs.RECORD)
        try:
            with open(path, encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            rec = {}
        rec = {k: v for k, v in rec.items() if k not in ("gate_sim", "layout")}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(path + ".new", path)

    def _take(self, root, design, kinds, before, code):
        rc, data, _ = self._sh("cd /root/out && tar -cz layout gate reports librelane.log 2>/dev/null", timeout=300)
        tmp = os.path.join(root, "out", ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        try:
            try:
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
                    t.extractall(tmp, filter="data")
            except (tarfile.TarError, EOFError, OSError) as e:
                if full(e):
                    raise LayerError(FULL) from None
                raise LayerError("流程中途停了，没有结果。看日志：\n" + (self.log()[-1500:] or type(e).__name__)) from None
            files = [*NEED, "layout/{}.gds".format(design["name"]), "layout/{}.nl.v".format(design["name"])]
            miss = [f for f in files if not os.path.isfile(os.path.join(tmp, f))]
            if miss:
                raise LayerError("流程没走完，缺 {}。看日志：\n{}".format("、".join(miss), self.log()[-1500:]))
            if {k: inputs.now(root, design, k) for k in kinds} != before:
                raise LayerError("出版图的时候设计被改过，这次不算，再跑一遍")
            for d in ("layout", "gate", "reports"):
                old = os.path.join(root, "out", d)
                shutil.rmtree(old, ignore_errors=True)
                if os.path.isdir(os.path.join(tmp, d)):
                    os.replace(os.path.join(tmp, d), old)
            if os.path.isfile(os.path.join(tmp, "librelane.log")):
                os.replace(os.path.join(tmp, "librelane.log"), os.path.join(root, "out", "librelane.log"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        inputs.record(root, kinds)  # 最后一步才记指纹：前面断了，判定就是未知
        got = report.make(root)
        if code != 0 and got["result"] == "pass":  # 流程自己说有错，19 项却没看出来：不能算通过
            self._forget(root)
            raise LayerError("流程报错（退出码 {}），这次不算。看日志：\n{}".format(code, self.log()[-1500:]))
        return got
