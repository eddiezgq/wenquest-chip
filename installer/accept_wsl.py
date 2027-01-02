# -*- coding: utf-8 -*-
"""“打开 WSL2”这一段的验收，用装好的软件自己的接口一步步走。在没开 WSL2 的 Windows 上跑：
python accept_wsl.py 安装文件夹 工作文件夹 步骤… [--layer 版图层.tar.gz]
步骤：look 看现在算什么状态；enable 点“打开 WSL2”；install 装版图层；layout 拿样板出一遍版图"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request


def start(app, work):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    p = subprocess.Popen([os.path.join(app, "python", "python.exe"), "-m", "wqchip.desktop", "--no-window", "--work", work], stdout=subprocess.PIPE, cwd=app,
                         env=env, text=True, encoding="utf-8")  # fmt: skip
    return p, json.loads(p.stdout.readline())["url"]


def talk(url, op, **q):
    base, token = url.split("/#")
    r = urllib.request.Request(base + "/api/" + op, json.dumps(q).encode(), {"X-WQ-Token": token})
    try:
        with urllib.request.urlopen(r, timeout=300) as a:
            return json.loads(a.read())
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read())}


def say(what, v):
    print("{} {}".format(what, json.dumps(v, ensure_ascii=False)[:1500]), flush=True)


def finish(url, job, limit=3600):
    if "id" not in job:
        return job
    t = time.time()
    while time.time() - t < limit:
        j = talk(url, "job", id=job["id"])
        if j["state"] != "running":
            return j
        time.sleep(3)
    return dict(j, state="太久")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("app")
    ap.add_argument("work")
    ap.add_argument("steps", nargs="+", choices=["look", "enable", "install", "layout"])
    ap.add_argument("--layer")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    p, url = start(a.app, a.work)
    try:
        for s in a.steps:
            t = time.time()
            if s == "look":
                v = talk(url, "state")
                v = v.get("layer", v)
            elif s == "layout":
                name = talk(url, "chip/copy", name="sample:wq-sens")["name"]
                j = finish(url, talk(url, "layout", name=name))
                v = {"state": j.get("state"), "error": j.get("error"), "result": talk(url, "chip", name=name).get("result")}
            else:
                j = finish(url, talk(url, "layer/" + s, **({"path": a.layer} if s == "install" else {})), 1500)
                v = {k: j.get(k) for k in ("state", "error", "result")}
            say("[{}] {:.0f} 秒".format(s, time.time() - t), v)
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)


if __name__ == "__main__":
    main()
