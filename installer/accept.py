# -*- coding: utf-8 -*-
"""安装包在干净 Windows 上的验收：装 → 没授权锁着 → 界面里从例子走到版图 19/19 → 导出 → 断网、没密钥照常 → 桌面图标开窗 → 卸载干净。
用法：python installer/accept.py 安装包.exe 版图层.tar.gz 截图文件夹"""

import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

from playwright.sync_api import sync_playwright

APP = os.path.join(os.environ["ProgramFiles"], "WenQuestChip")
PY = os.path.join(APP, "python", "python.exe")
WORK = r"C:\用户 测试\问渠 芯片"
SYS = os.pathsep.join([r"C:\Windows\System32", r"C:\Windows", r"C:\Windows\System32\WindowsPowerShell\v1.0"])  # 电脑上别的工具一概看不见
bad = []


def check(ok, what):
    print("{} {}".format("好" if ok else "**不好**", what), flush=True)
    if not ok:
        bad.append(what)


def start(work=WORK):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "ANTHROPIC", "DEEPSEEK"))}
    p = subprocess.Popen([PY, "-m", "wqchip.desktop", "--no-window", "--work", work], stdout=subprocess.PIPE, cwd=APP, env=dict(env, PATH=SYS), text=True, encoding="utf-8")
    return p, json.loads(p.stdout.readline())["url"]


def distros():
    r = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, env=dict(os.environ, WSL_UTF8="1"))
    return sorted(r.stdout.decode("utf-8", "replace").replace("\0", "").split())


def main(setup, layer, shots):
    os.makedirs(shots, exist_ok=True)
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
        g.wait_for_selector("#person", timeout=300000)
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
        g.keyboard.press("Escape")
        t = time.time()
        g.click("#chips button >> nth=0")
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
