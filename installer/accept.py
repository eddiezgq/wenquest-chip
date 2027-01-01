# -*- coding: utf-8 -*-
"""安装包在干净 Windows 上的验收：装 → 没授权锁着 → 界面里从例子走到版图 19/19 → 导出 → 断网、没密钥照常 → 桌面图标开窗 → 卸载干净。
用法：python installer/accept.py 安装包.exe 版图层.tar.gz 截图文件夹"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

import bundle
from playwright.sync_api import sync_playwright

APP = os.path.join(os.environ["ProgramFiles"], "WenQuestChip")
USER = r"C:\Users\张 三"  # 中文用户名：个人文件夹、临时文件夹都在带中文和空格的路径里
LOCAL = os.path.join(USER, "AppData", "Local")
TEMP = os.path.join(LOCAL, "Temp")
WORK = os.path.join(LOCAL, "WenQuestChip")  # 不指定时软件自己选的地方
SYS = os.pathsep.join([r"C:\Windows\System32", r"C:\Windows", r"C:\Windows\System32\WindowsPowerShell\v1.0"])  # 电脑上别的工具一概看不见
bad = []


def check(ok, what):
    print("{} {}".format("好" if ok else "**不好**", what), flush=True)
    if not ok:
        bad.append(what)


def start(work=None, app=APP):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "ANTHROPIC", "DEEPSEEK"))}
    p = subprocess.Popen([os.path.join(app, "python", "python.exe"), "-m", "wqchip.desktop", "--no-window", *(["--work", work] if work else [])], stdout=subprocess.PIPE, cwd=app, env=dict(env, PATH=SYS, USERPROFILE=USER, LOCALAPPDATA=LOCAL, TEMP=TEMP, TMP=TEMP), text=True, encoding="utf-8")
    return p, json.loads(p.stdout.readline())["url"]


def small_disk():
    """一块 64 MB 的小磁盘 V:，用来写满"""
    with open("disk.txt", "w") as f:
        f.write("create vdisk file=C:\\small.vhd maximum=64 type=expandable\nattach vdisk\ncreate partition primary\nformat fs=ntfs quick\nassign letter=V\n")
    subprocess.run(["diskpart", "/s", "disk.txt"], check=True, stdout=subprocess.DEVNULL)


def fill(path):
    """写到一个字节也写不进"""
    with open(path, "wb", buffering=0) as f:
        size = 1 << 20
        while size:
            try:
                f.write(b"x" * size)
            except OSError:
                size //= 2


def talk(url, op, **q):
    base, token = url.split("/#")
    r = urllib.request.Request(base + "/api/" + op, json.dumps(q).encode(), {"X-WQ-Token": token})
    try:
        with urllib.request.urlopen(r, timeout=300) as a:
            return json.loads(a.read())
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read())}


def finish(url, job):
    while (j := talk(url, "job", id=job["id"]))["state"] == "running":
        time.sleep(5)
    return j


def trouble():
    """出版图到一半软件被强关、磁盘满：都不能留半成品当成品，收拾完能接着用"""
    small_disk()
    work, name = r"V:\设计", "wq-sens"
    p, url = start(work)
    talk(url, "chip/copy", name="sample:" + name)
    check(talk(url, "chip", name=name)["result"] == "pass", "复制的样板本来是通过")
    talk(url, "layout", name=name)
    time.sleep(60)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL)
    p, url = start(work)
    check(talk(url, "chip", name=name)["result"] == "unknown", "出版图到一半强关软件：重开后判“还不知道”")
    job = talk(url, "layout", name=name)  # 马上再来一次，旧的那一遍不能捣乱
    time.sleep(60)
    fill("V:\\fill")
    j = finish(url, job)
    print(json.dumps(j, ensure_ascii=False)[:600])
    check(j["state"] == "failed" and "磁盘满" in json.dumps(j["error"], ensure_ascii=False), "存结果时磁盘满了：说清楚")
    c = talk(url, "chip", name=name)
    check(c["result"] == "unknown", "磁盘满了：判“还不知道”")
    check("error" in talk(url, "chip/copy", name="sample:wq-pwm3") and os.listdir(os.path.join(work, "chips")) == [name], "磁盘满了复制：不留半颗")
    os.remove("V:\\fill")
    j = finish(url, talk(url, "layout", name=name))
    c = talk(url, "chip", name=name)
    check(j["state"] == "done" and c["result"] == "pass", "腾出空间再跑：19 项全过 {}".format(j["error"] or ""))
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL)


def only_me():
    """“只给我自己装”又是中文用户名：程序在 C:\\Users\\张 三\\ 下面，例子照样走到确认页"""
    app = os.path.join(LOCAL, "Programs", "WenQuestChip")
    shutil.copytree(APP, app)
    p, url = start(os.path.join(USER, "另一处"), app)
    j = finish(url, talk(url, "example", key=talk(url, "examples")["rows"][0]["key"]))
    check(j["state"] == "done", "程序装在中文文件夹里：例子走到确认页 {}".format(j["error"] or ""))
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL)


def offline():
    """断网（防火墙拦住自带的 Python）：例子照走，叫 AI 说清是网络的事，查新版本不报错"""
    exe, rule = os.path.join(APP, "python", "python.exe"), "name=wq-offline"
    subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule", rule, "dir=out", "action=block", "program=" + exe], check=True, stdout=subprocess.DEVNULL)
    cut = subprocess.run([exe, "-c", "import urllib.request as u; u.urlopen('https://github.com', timeout=20)"], capture_output=True).returncode
    check(cut != 0, "网真的断了")
    p, url = start(os.path.join(USER, "断网"))
    check("error" not in talk(url, "update"), "断网：查新版本不报错")
    j = finish(url, talk(url, "example", key=talk(url, "examples")["rows"][0]["key"]))
    check(j["state"] == "done", "断网：例子照样走到确认页 {}".format(j["error"] or ""))
    talk(url, "key", who=talk(url, "state")["ai"]["models"][-1]["id"], value="offline-not-a-real-key-0000")
    j = finish(url, talk(url, "design", requirement="单相半桥 PWM，SPI 模式 0"))
    print(json.dumps(j["error"], ensure_ascii=False))
    check(j["state"] == "failed" and "网络" in j["error"]["zh"] and "network" in j["error"]["en"], "断网：叫 AI 说清是网络的事")
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL)
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", rule], stdout=subprocess.DEVNULL)


def edition():
    """国内版：装好的每个文件里都没有别家模型的名字，设置里只有 DeepSeek"""
    p, url = start(os.path.join(USER, "看版本"))
    s = talk(url, "state")
    names = [m["name"] for m in s["ai"]["models"]]
    print(s["edition"], names)
    if s["edition"] == "cn":
        left = bundle.scan(APP)
        check(not left, "国内版：装好的文件里没有别家模型的名字 {}".format(left[:5]))
        check(names == ["DeepSeek"], "国内版：设置里只有 DeepSeek")
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL)


def distros():
    r = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, env=dict(os.environ, WSL_UTF8="1"))
    return sorted(r.stdout.decode("utf-8", "replace").replace("\0", "").split())


def main(setup, layer, shots):
    os.makedirs(shots, exist_ok=True)
    os.makedirs(TEMP)
    subprocess.run(["wsl.exe", "--import", "someone-else", r"C:\other", layer, "--version", "2"], check=True, stdout=subprocess.DEVNULL)
    t = time.time()
    r = subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ALLUSERS", "/LANG=zh", "/LOG=" + os.path.join(shots, "setup.log")])
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(APP) for f in fs)
    check(r.returncode == 0, "装好，{:.0f} 秒，{:.0f} MB".format(time.time() - t, size / 1e6))
    before = {os.path.join(d, f) for d, _, fs in os.walk(APP) for f in fs}

    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge")
        errs = []

        def tab(url, lang="zh-CN"):
            g = b.new_page(viewport={"width": 1380, "height": 880}, locale=lang)
            g.set_default_timeout(60000)
            g.on("pageerror", lambda e: errs.append(str(e)))
            g.goto(url)
            return g

        p, url = start()
        g = tab(url)
        g.wait_for_selector("#gate:not([hidden])")
        g.screenshot(path=os.path.join(shots, "1-授权.png"))
        check(not g.is_visible("#left"), "没授权码：锁着")
        p.kill()
        os.replace(os.path.join(APP, "RELEASE"), os.path.join(shots, "RELEASE"))  # 后面的步骤不验授权

        p, url = start()
        g = tab(url)
        g.wait_for_selector("#start")
        g.screenshot(path=os.path.join(shots, "2-开始.png"))
        check(g.is_disabled("#ask"), "没密钥：不能叫 AI，例子能放")
        t = time.time()
        g.click("#start button >> nth=0")
        try:
            g.wait_for_selector("#person", timeout=300000)
        except Exception:
            g.screenshot(path=os.path.join(shots, "没走到确认页.png"))
            print(g.inner_text("#msg"))
            raise
        check(True, "例子走到确认页，{:.0f} 秒".format(time.time() - t))
        g.screenshot(path=os.path.join(shots, "3-确认页.png"))
        g.fill("#person", "验收")
        g.click(".tools .go")
        g.wait_for_selector(".empty", timeout=300000)
        check("还不知道" in g.inner_text("#verdict"), "确认了、没出版图：判“还不知道”")
        g.click(".tools .go")  # 没装版图层：带到设置
        g.wait_for_selector("#lfile")
        g.screenshot(path=os.path.join(shots, "4-装版图层.png"))
        t = time.time()
        g.fill("#lfile", layer)
        g.click("#lay .go")
        g.wait_for_selector("#bar:not([hidden])")
        g.wait_for_selector("#bar", state="hidden", timeout=600000)
        check("wqchip" in distros(), "界面里装好版图层，{:.0f} 秒".format(time.time() - t))
        t = time.time()
        g.click(".tools .go")
        time.sleep(40)
        g.screenshot(path=os.path.join(shots, "5-在出版图.png"))
        g.wait_for_selector("#bar", state="hidden", timeout=1800000)
        time.sleep(3)
        n = g.locator("#right summary b.pass").count()
        check(n == 19, "版图：{}/19 通过，{}，{:.0f} 秒".format(n, g.inner_text("#verdict"), time.time() - t))
        if n != 19:
            print(g.inner_text("#msg"))
        g.screenshot(path=os.path.join(shots, "6-版图.png"))
        g.click(".tools button >> text=导出资料包")
        g.wait_for_selector("text=导出好了")
        z = zipfile.ZipFile(os.path.join(WORK, "exports", "half_bridge_pwm.zip")).namelist()
        check(any(x.endswith(".gds") for x in z) and any(x.endswith("verdict.txt") for x in z), "资料包里有版图文件和判定")
        g.click("#lang")
        g.wait_for_selector("text=Export package")
        g.wait_for_selector("#stage img[src]")
        time.sleep(2)
        g.screenshot(path=os.path.join(shots, "7-英文.png"))
        g.fill("#req", "x")
        p.kill()
        check(not errs, "页面没有报错 {}".format(errs))
        b.close()

    edition()
    only_me()
    offline()
    trouble()
    after = {os.path.join(d, f) for d, _, fs in os.walk(APP) for f in fs} | {os.path.join(APP, "RELEASE")}
    check(after == before, "没往安装文件夹里写东西 {}".format(sorted(after - before)[:5]))
    os.replace(os.path.join(shots, "RELEASE"), os.path.join(APP, "RELEASE"))

    # 桌面图标：开自己的窗口；窗口关了，服务过几分钟自己退
    ps = lambda c: subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + c], capture_output=True, text=True, encoding="utf-8").stdout  # noqa: E731
    ps(r"Start-Process ($env:PUBLIC + '\Desktop\问渠芯片.lnk')")
    time.sleep(15)
    q = "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '%s' } | ForEach-Object ProcessId"
    check(bool(ps(q % r"msedge.*--app=http://127").strip()), "桌面图标开出自己的窗口")
    ps("Get-Process msedge | Stop-Process -Force")
    time.sleep(200)
    check(not ps(q % r"pythonw.*wqchip\.desktop").strip(), "窗口关了，服务自己退了")

    subprocess.run([os.path.join(APP, "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
    for _ in range(60):
        if not os.path.exists(APP):
            break
        time.sleep(1)
    check(not os.path.exists(APP), "卸干净了")
    check(distros() == ["someone-else"], "版图层一起卸了，别人的 Linux 没动 {}".format(distros()))
    check(os.path.isdir(os.path.join(WORK, "chips", "half_bridge_pwm")), "用户的设计还在")
    shutil.rmtree(WORK, ignore_errors=True)
    print("验收{}".format("没过：" + "；".join(bad) if bad else "全过"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
