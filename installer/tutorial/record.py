# -*- coding: utf-8 -*-
"""在 Windows 上录教程（真界面，不用截图）：python record.py <安装文件夹> <版图层文件> <输出文件夹> --lang zh|en

鼠标是真移过去、真点的。每个镜头一段 mp4，长的等待在合成时剪掉。"""

import argparse
import json
import os
import shutil
import subprocess
import time

import pyautogui
import yaml
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 9333
EASE = pyautogui.easeInOutQuad
pyautogui.FAILSAFE = False


class Show:
    def __init__(self, root, layer, out, lang, pw):
        self.out, self.layer, self.lang, self.work = out, layer, lang, r"C:\WenQuest"
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(out, exist_ok=True)
        rel = os.path.join(root, "RELEASE")  # 录的时候不验授权
        if os.path.exists(rel):
            os.remove(rel)
        self.app = subprocess.Popen([os.path.join(root, "python", "python.exe"), "-m", "wqchip.desktop", "--no-window", "--work", self.work], cwd=root,
                                    stdout=subprocess.PIPE, text=True, encoding="utf-8")  # fmt: skip
        url = json.loads(self.app.stdout.readline())["url"]
        edge = os.path.join(os.environ["ProgramFiles(x86)"], "Microsoft", "Edge", "Application", "msedge.exe")
        self.edge = subprocess.Popen([edge, "--app=" + url, "--user-data-dir=" + os.path.join(self.work, "window"), "--no-first-run", "--start-maximized",
                                      "--force-device-scale-factor=1.35", "--remote-debugging-port={}".format(PORT),
                                      "--lang=" + ("zh-CN" if lang == "zh" else "en-US")])  # fmt: skip
        for _ in range(60):
            try:
                self.browser = pw.chromium.connect_over_cdp("http://127.0.0.1:{}".format(PORT))
                break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        self.page = next(p for c in self.browser.contexts for p in c.pages if "127.0.0.1" in p.url)
        self.page.set_default_timeout(60000)
        self.page.wait_for_selector("#start")
        if self.page.evaluate("document.documentElement.lang").startswith("zh") != (lang == "zh"):
            self.page.click("#lang")
            time.sleep(1)
        self.measure()

    def measure(self):
        """网页坐标 → 屏幕坐标：真移两次鼠标，问网页看到的是哪"""
        self.page.evaluate("window.__m=[];addEventListener('mousemove',e=>window.__m=[e.clientX,e.clientY])")
        seen = []
        for at in ((700, 500), (1100, 800)):
            pyautogui.moveTo(at[0] - 5, at[1] - 5)
            pyautogui.moveTo(*at, duration=0.3)
            time.sleep(0.4)
            seen.append((at, self.page.evaluate("window.__m")))
        (a, p), (b, q) = seen
        self.k = (b[0] - a[0]) / (q[0] - p[0])
        self.off = a[0] - p[0] * self.k, a[1] - p[1] * self.k
        print("换算", self.k, self.off, flush=True)

    # ---------------------------------------------------------------- 录、鼠标
    def film(self, name):
        self.rec = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30", "-i", "desktop", "-c:v", "libx264", "-preset",
                                     "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", os.path.join(self.out, name + ".mp4")], stdin=subprocess.PIPE)  # fmt: skip
        time.sleep(1)

    def cut(self):
        self.rec.communicate(b"q", timeout=60)

    def to(self, sel, secs=0.9, dx=0.5, dy=0.5):
        e = self.page.locator(sel).first
        e.scroll_into_view_if_needed()
        time.sleep(0.2)
        b = e.bounding_box()
        pyautogui.moveTo(self.off[0] + (b["x"] + b["width"] * dx) * self.k, self.off[1] + (b["y"] + b["height"] * dy) * self.k, duration=secs, tween=EASE)
        time.sleep(0.3)

    def click(self, sel, wait=0.8):
        self.to(sel)
        pyautogui.click()
        time.sleep(wait)

    def type(self, sel, text):
        self.click(sel, 0.2)
        self.page.locator(sel).first.press_sequentially(text, delay=45)

    def wheel(self, n, gap=0.35):
        for _ in range(abs(n)):
            pyautogui.scroll(-120 if n > 0 else 120)
            time.sleep(gap)

    def done(self, secs):
        self.page.wait_for_selector("#bar:not([hidden])", timeout=20000)
        self.page.wait_for_selector("#bar", state="hidden", timeout=secs * 1000)
        msg = self.page.inner_text("#msg") if self.page.is_visible("#msg") else ""
        if msg:
            raise SystemExit("界面报错：" + msg)
        time.sleep(4)

    # ---------------------------------------------------------------- 镜头
    def start(self):
        self.to("#start h1", 1.2)
        self.to("#start button", 1.5, dx=-3)
        time.sleep(2)

    def example(self):
        self.click("#start button >> nth=0", 0.1)
        self.done(300)
        self.page.wait_for_selector("#person")

    def read(self):
        self.to("#mid iframe", 1, dy=0.6)
        time.sleep(3)
        row = self.page.frame_locator("#mid iframe").locator("tr.default").first  # 滚到“用了默认值”的那几行
        for _ in range(40):
            if row.bounding_box()["y"] < 420:
                break
            self.wheel(1, 0.3)
        time.sleep(4)

    def confirm(self):
        self.type("#person", "Eddie")
        time.sleep(0.5)
        self.click(".tools .go", 0.1)
        self.done(300)
        self.page.wait_for_selector(".empty")

    def layer_(self):
        self.click("#b-set", 2)
        self.to("#lay p >> nth=0", 1.2)
        time.sleep(2)
        self.type("#lfile", self.layer)
        self.click("#lay .go", 0.1)
        self.done(600)

    def layout(self):
        self.click(".tools .go", 0.1)
        self.done(2400)
        if self.page.locator("#right summary b.pass").count() != 19:
            raise SystemExit("版图没全过：" + self.page.inner_text("#right"))

    def verdict(self):
        self.to("#verdict", 1)
        time.sleep(1)
        self.click("#right summary >> nth=4", 2)
        self.click("#right summary >> nth=6", 3)

    def zoom(self):
        self.to("#stage", 1, 0.45, 0.45)
        self.wheel(-7, 0.3)
        time.sleep(1)
        pyautogui.mouseDown()
        pyautogui.moveRel(-260, -160, duration=1.6, tween=EASE)
        pyautogui.mouseUp()
        time.sleep(0.8)
        self.click("#mid select", 0.6)
        pyautogui.press("down", presses=2, interval=0.4)
        pyautogui.press("enter")
        time.sleep(3)

    def export(self):
        self.click(".tools button >> text=" + ("导出资料包" if self.lang == "zh" else "Export package"), 1)
        self.page.wait_for_selector(".tools [role=status] button")
        self.to(".tools [role=status]", 0.8, dx=0.3)
        time.sleep(3)

    def ask(self):
        self.click("#b-new", 1)
        self.click("#start button >> nth=" + ("2" if self.lang == "zh" else "1"), 0.1)
        self.done(300)
        self.click("#a0", 0.3)
        self.page.locator("#a0").press_sequentially("SPI 模式 0" if self.lang == "zh" else "115200", delay=80)
        time.sleep(3)

    def end(self):
        self.click("#chips button >> nth=0", 4)
        self.to("#right > p.soft:last-child", 1)
        time.sleep(2)

    def close(self):
        if getattr(self, "rec", None) and self.rec.poll() is None:
            self.cut()
        for p in (self.edge, self.app):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("layer")
    ap.add_argument("out")
    ap.add_argument("--lang", choices=["zh", "en"], required=True)
    a = ap.parse_args()
    with open(os.path.join(HERE, "script.yaml"), encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    with sync_playwright() as pw:
        s = Show(a.root, a.layer, os.path.abspath(a.out), a.lang, pw)
        try:
            for i, q in enumerate(doc["shots"]):
                print("镜头", i + 1, q["do"], flush=True)
                s.film(q["do"])
                getattr(s, {"layer": "layer_"}.get(q["do"], q["do"]))()
                s.cut()
        except BaseException:
            pyautogui.screenshot(os.path.join(a.out, "出错时.png"))
            raise
        finally:
            s.close()


if __name__ == "__main__":
    main()
