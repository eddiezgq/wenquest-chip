# -*- coding: utf-8 -*-
"""桌面版要做的事：写需求出设计、人确认、出版图、看判定、导出。不管界面，不管网页（那是 service.py、panel.html）。

工作文件夹：drafts/ 每次 AI 运行一份（没做成的也留）；chips/ 确认过的芯片；exports/ 导出的包。"""

import contextlib
import datetime
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import zipfile

from .. import handbook, report
from ..ai import confirm, loop, models, page
from ..blocks import LIBRARY
from ..schema import design as D
from . import layer, words, wq_license

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
EXAMPLES = os.path.join(HERE, "examples")
SAMPLES = os.path.join(ROOT, "designs")
PRODUCT = "wqchip"
MAX_REQUIREMENT = 2000
ONE_DESIGN_USD = 1.0  # 一次设计最多花多少
LABELS = {"deepseek": "DeepSeek"}
if models.models_intl:
    LABELS[models.models_intl.NAME] = models.models_intl.LABEL
IDENT = re.compile(r"[A-Za-z0-9_-]{1,80}")


def _two(v):
    return {"zh": v[0], "en": v[1]}


class Say(ValueError):
    """要告诉用户的话"""


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(path, value):
    """先写旁边再换上：断电也不会留下半个文件"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        f.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1) + "\n")
    os.replace(path + ".new", path)


@contextlib.contextmanager
def _clean(path):
    """没写成就删掉，不占着磁盘"""
    try:
        yield
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(path)
        raise


def edition():
    try:
        with open(os.path.join(HERE, "EDITION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "intl"


class Keys:
    """密钥：环境变量优先，其次本机文件（只有本人可读）。只告诉别人“有没有”，不给值"""

    def __init__(self, folder):
        self.path = os.path.join(folder, "ai-keys.json")

    def get(self, who):
        name = models.MODELS[who]["key"]
        return os.environ.get(name) or (read(self.path) or {}).get(name) or ""

    def put(self, who, value):
        value = str(value or "").strip()
        if value and (not value.isascii() or not 20 <= len(value) <= 300 or any(c.isspace() for c in value)):
            raise Say("这不像一个密钥")
        d = read(self.path) or {}
        d.pop(models.MODELS[who]["key"], None)
        if value:
            d[models.MODELS[who]["key"]] = value
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f)


class Jobs:
    """慢活放后台，一次一件；能看到做到哪，能停"""

    def __init__(self):
        self.all, self.lock = {}, threading.Lock()

    def busy(self):
        return next((j for j in self.all.values() if j["state"] == "running"), None)

    def start(self, kind, fn, about=None):
        """fn(tell, stop) → 结果。tell(说明, 0–1, 秒)"""
        with self.lock:
            if self.busy():
                raise Say("上一件事还没做完，等它做完再来")
            n = "job{}".format(len(self.all) + 1)
            job = self.all[n] = {"id": n, "kind": kind, "about": about, "state": "running", "step": "准备", "part": 0.0, "since": time.time(),
                                 "result": None, "error": None, "stop": threading.Event()}  # fmt: skip

        def tell(step, part=None, _=None):
            job["step"], job["part"] = step, job["part"] if part is None else part
            if job["stop"].is_set() and kind == "design":
                raise layer.Cancelled("停下了")

        def go():
            try:
                job["result"], job["state"] = fn(tell, job["stop"]), "done"
            except layer.Cancelled as e:
                job["error"], job["state"] = str(e), "stopped"
            except Exception as e:  # noqa: BLE001 —— 后台出错要让界面看见
                job["error"], job["state"] = layer.FULL if layer.full(e) else str(e)[:2500] or type(e).__name__, "failed"

        threading.Thread(target=go, daemon=True).start()
        return self.show(n)

    def show(self, n):
        if n not in self.all:
            raise Say("没有这件事")
        j = self.all[n]
        return {**{k: v for k, v in j.items() if k != "stop"}, "seconds": int(time.time() - j["since"])}

    def cancel(self, n):
        self.show(n)
        self.all[n]["stop"].set()
        return self.show(n)


class Core:
    def __init__(self, work, release=None, lay=None):
        self.work, self.release = work, release
        self.drafts, self.chips = os.path.join(work, "drafts"), os.path.join(work, "chips")
        os.makedirs(self.drafts, exist_ok=True)
        os.makedirs(self.chips, exist_ok=True)
        for d in glob.glob(os.path.join(self.chips, ".new-*")):  # 上次没写完的
            shutil.rmtree(d, ignore_errors=True)
        self.keys, self.jobs, self.model = Keys(work), Jobs(), models.Model
        self.layer = lay or layer.Layer(os.path.join(work, "layer"))
        self.settings = os.path.join(work, "settings.json")

    # ---------------------------------------------------------------- 状态、语言、授权
    def state(self):
        busy = self.jobs.busy()
        return {"version": self.release or "dev", "edition": edition(), "lang": self.lang(), "licence": self.licence(), "ai": self.ai(),
                "layer": dict(self.layer.status(), size=(self.layer.info or {}).get("size"), wants=(self.layer.info or {}).get("version")),
                "work": self.work, "drafts": self.list_drafts(), "chips": self.list_chips(), "job": self.jobs.show(busy["id"]) if busy else None}  # fmt: skip

    def lang(self, new=None):
        s = read(self.settings) or {}
        if new is not None:
            if new not in ("zh", "en"):
                raise Say("只能选中文或英文")
            write(self.settings, dict(s, lang=new))
            return new
        return s.get("lang") or ("zh" if edition() == "cn" else None)

    def licence(self):
        """没装安装包（源码直接跑）不要授权码"""
        if not self.release:
            return {"need": False, "ok": True}
        st = wq_license.status()
        return {"need": True, "ok": st["ok"], "reason": st["reason"], "days_left": st.get("days_left", 0)}

    def licence_put(self, code):
        wq_license.save(str(code or ""))
        got = self.licence()
        if not got["ok"]:
            raise Say("授权码不对或已到期，请重新粘贴")
        return got

    def update(self):
        """有新版就告诉版本号和下载页；没网当没有。不自动下载"""
        if not self.release:
            return {"new": None}
        region = "cn" if edition() == "cn" else wq_license.status().get("region", "us")
        got = wq_license.check_update(PRODUCT, self.release, region)
        return {"new": got["version"] if got else None, "page": wq_license.DOWNLOAD[region]}

    # ---------------------------------------------------------------- AI
    def order(self):
        first = sorted(models.MODELS, key=lambda w: (w == "deepseek") != (edition() == "cn"))
        return [w for w in first if self.keys.get(w)]

    def ai(self):
        return {"models": [{"id": w, "name": LABELS[w], "has": bool(self.keys.get(w))} for w in models.MODELS], "use": (self.order() or [None])[0]}

    def ai_key(self, who, value):
        if who not in models.MODELS:
            raise Say("没有这家模型")
        self.keys.put(who, value)
        return self.ai()

    def design(self, requirement):
        requirement = str(requirement or "").strip()
        if not requirement:
            raise Say("先写一段需求")
        if len(requirement) > MAX_REQUIREMENT:
            raise Say("需求太长，最多 {} 个字".format(MAX_REQUIREMENT))
        if not self.order():
            raise Say("还没填 AI 密钥")
        who = self.order()[0]

        def go(tell, stop):
            m = self.model(who, ONE_DESIGN_USD, env={models.MODELS[who]["key"]: self.keys.get(who)})
            tell("AI 在看需求、挑功能块", 0.1)
            try:
                res = loop.run(requirement, m, tell=lambda s: tell(s, 0.5))
            except (models.AiError, layer.Cancelled) as e:
                self._keep({"requirement": requirement, "status": "failed", "by": m.by(), "problems": [str(e)], "rounds": []}, m.spent)
                raise
            return self._keep(loop.record(res), m.spent, page.render(res))

        return self.jobs.start("design", go)

    def _keep(self, rec, usd=0.0, html=None, key=None):
        """每次运行都留一份，做成没做成都留 → 编号"""
        n = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        while os.path.exists(os.path.join(self.drafts, n)):
            n += "b"
        root = os.path.join(self.drafts, n)
        info = {"id": n, "status": rec["status"], "requirement": rec["requirement"], "by": rec["by"], "usd": round(usd, 4), "example": key}
        if html:
            write(os.path.join(root, "page.html"), html)
        write(os.path.join(root, "record.json"), rec)
        write(os.path.join(root, "info.json"), info)  # 最后写：没有它的不算一份
        return n

    def examples(self):
        """lang：需求是哪种话写的。界面是哪种话就放哪种"""
        rows = [(k, read(os.path.join(EXAMPLES, k + ".json"))["requirement"]) for k in ("half-bridge", "stepper", "counter", "quadrature", "speed")]
        return [{"key": k, "requirement": r, "lang": "zh" if words.HAN.search(r) else "en"} for k, r in rows]

    def example(self, key):
        """放例子：AI 的回答是录好的，检查是现在真跑的。不要密钥"""
        rec = read(os.path.join(EXAMPLES, str(key) + ".json")) if IDENT.fullmatch(str(key)) else None
        if not rec:
            raise Say("没有这份设计")

        def go(tell, stop):
            tell("重做一遍检查", 0.1)
            res = loop.run(rec["requirement"], loop.Replay(rec), tell=lambda s: tell(s, 0.5))
            return self._keep(loop.record(res), 0.0, page.render(res), key)

        return self.jobs.start("design", go)

    def list_drafts(self):
        got = [read(p) for p in glob.glob(os.path.join(self.drafts, "*", "info.json"))]
        return sorted((x for x in got if x), key=lambda x: x["id"], reverse=True)[:100]

    def _draft(self, n):
        root = os.path.join(self.drafts, str(n))
        if not IDENT.fullmatch(str(n)) or not os.path.isfile(os.path.join(root, "info.json")):
            raise Say("没有这份设计")
        return root

    def draft(self, n):
        root = self._draft(n)
        info, rec, html = read(os.path.join(root, "info.json")), read(os.path.join(root, "record.json")), None
        if os.path.exists(os.path.join(root, "page.html")):
            with open(os.path.join(root, "page.html"), encoding="utf-8") as f:
                html = f.read()
        return {**info, "page": html, "asks": rec.get("asks", []), "problems": [words.both(x) for x in rec.get("problems", [])]}

    # ---------------------------------------------------------------- 芯片
    def confirm(self, n, person):
        root = self._draft(n)
        if read(os.path.join(root, "info.json"))["status"] != "ready":
            raise Say("这份设计还没做好，不能确认")
        if not str(person or "").strip():
            raise Say("要写明是谁确认的")
        rec = read(os.path.join(root, "record.json"))

        def go(tell, stop):
            tell("重做一遍检查", 0.1)
            tmp = os.path.join(self.chips, ".new-" + str(n))
            shutil.rmtree(tmp, ignore_errors=True)
            try:
                res = confirm.confirm(rec, tmp, str(person).strip()[:80], say=lambda *_: tell("重做一遍检查", 0.5))
                shutil.copy(os.path.join(root, "page.html"), os.path.join(tmp, "ai", "page.html"))
                name, k = res["design"]["name"], 1
                while os.path.exists(os.path.join(self.chips, name)):
                    k += 1
                    name = "{}-{}".format(res["design"]["name"], k)
                os.replace(tmp, os.path.join(self.chips, name))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            return name

        return self.jobs.start("confirm", go)

    def _chip(self, name, mine=False):
        name = str(name)
        sample = name.startswith("sample:")
        root = os.path.join(SAMPLES if sample else self.chips, name.split(":")[-1])
        if not IDENT.fullmatch(name.split(":")[-1]) or not os.path.isfile(os.path.join(root, "design.yaml")):
            raise Say("没有这颗芯片")
        if mine and sample:
            raise Say("样板不能改，先复制一份")
        return root

    def list_chips(self):
        out = []
        for base, mark in ((self.chips, ""), (SAMPLES, "sample:")):
            for p in sorted(glob.glob(os.path.join(base, "*", "design.yaml")), key=os.path.getmtime, reverse=True):
                root = os.path.dirname(p)
                try:
                    r = report.make(root)
                    out.append({"name": mark + os.path.basename(root), "title": r["title"], "result": r["result"], "sample": bool(mark)})
                except D.DesignError:  # 坏了一颗，不耽误看别的
                    out.append({"name": mark + os.path.basename(root), "title": {"zh": os.path.basename(root), "en": os.path.basename(root)},
                                "result": "broken", "sample": bool(mark)})  # fmt: skip
        return out

    def chip(self, name):
        root = self._chip(name)
        r = report.make(root)
        pics = sorted(os.path.basename(p) for p in glob.glob(os.path.join(root, "out", "layout", "*.png")))
        who = read(os.path.join(root, "ai", "confirmed.json"))
        meta = read(os.path.join(root, "out", "layout", "result.json")) or {}
        return {**r, "name": str(name), "pictures": pics, "confirmed": who, "has_page": os.path.exists(os.path.join(root, "ai", "page.html")),
                "sample": str(name).startswith("sample:"), "area_um2": meta.get("die_area_um2"), "cells": meta.get("logic_cells"),
                "tries": [x.get("next") for x in read(os.path.join(root, "out", "layout", "attempts.json")) or [] if x.get("next")]}  # fmt: skip

    def chip_page(self, name):
        try:
            with open(os.path.join(self._chip(name), "ai", "page.html"), encoding="utf-8") as f:
                return {"page": f.read()}
        except OSError:
            raise Say("没找到这个文件") from None

    def picture(self, name, pic):
        path = os.path.join(self._chip(name), "out", "layout", str(pic))
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.png", str(pic)) or not os.path.isfile(path):
            raise Say("没有这张图")
        with open(path, "rb") as f:
            return f.read()

    def copy(self, name):
        root, k = self._chip(name), 1
        base = to = str(name).split(":")[-1]
        while os.path.exists(os.path.join(self.chips, to)):
            k += 1
            to = "{}-{}".format(base, k)
        new = os.path.join(self.chips, ".new-" + to)  # 齐了才换上：断电、磁盘满都不留半颗
        shutil.rmtree(new, ignore_errors=True)
        try:
            shutil.copytree(root, new, ignore=shutil.ignore_patterns("__pycache__"))
            os.replace(new, os.path.join(self.chips, to))
        except (OSError, shutil.Error):
            shutil.rmtree(new, ignore_errors=True)
            raise Say("没复制成，可能是磁盘满了。腾出空间再来一次") from None
        return {"name": to}

    def layout(self, name):
        root = self._chip(name, mine=True)
        return self.jobs.start("layout", lambda tell, stop: self.layer.run(root, tell, stop)["result"], about=str(name))

    def export(self, name):
        """资料包：设计、代码、版图、判定、AI 记录。还没出版图的也能导，判定照写未知"""
        root, r = self._chip(name), report.make(self._chip(name))
        base = str(name).split(":")[-1]
        path = os.path.join(self.work, "exports", base + ".zip")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with _clean(path + ".new"), zipfile.ZipFile(path + ".new", "w", zipfile.ZIP_DEFLATED) as z:
            for d, subs, fs in os.walk(root):
                subs[:] = [s for s in subs if s != "__pycache__" and not s.startswith(".")]
                for f in fs:
                    p = os.path.join(d, f)
                    z.write(p, base + "/" + os.path.relpath(p, root).replace(os.sep, "/"))
            z.writestr(base + "/判定.txt", report.text(r, "zh"))
            z.writestr(base + "/verdict.txt", report.text(r, "en"))
        os.replace(path + ".new", path)
        return {"path": path, "result": r["result"]}

    def show_file(self, path):
        """在文件夹里指出来。只许工作文件夹里的"""
        path = os.path.realpath(str(path))
        if not path.startswith(os.path.realpath(self.work) + os.sep) or not os.path.exists(path):
            raise Say("没找到这个文件")
        if platform.system() == "Windows":
            subprocess.Popen(["explorer", "/select,", path])
        return {"ok": True}

    # ---------------------------------------------------------------- 功能块、版图层
    def blocks(self):
        """功能块手册：参数、端口、证明过什么"""
        rec, out = read(handbook.RECORD) or {}, []
        for k, cls in LIBRARY.items():
            b = cls(cls.SETS[1])
            ports = [p for p in b.ports()][: 5 if k == "regfile" else None]
            proven = [v for n, v in b.PROPS.items() if n.startswith("p_")] if k != "regfile" else []
            out.append({"type": k, "title": _two(cls.TITLE), "about": _two(cls.ABOUT),
                        "params": [{"name": n, "range": "、".join(map(str, d.choices)) if d.choices else "{}–{}".format(d.lo, d.hi),
                                    "default": d.default, "what": _two((d.zh, d.en))} for n, d in cls.PARAMS.items()],
                        "ports": [{"name": p.name, "dir": p.dir, "what": _two((p.zh, p.en))} for p in ports],
                        "proven": [_two(v) for v in proven], "faults": rec.get(k, {}).get("mutation", {}).get("total")})  # fmt: skip
        return out

    def layer_enable(self):
        return self.jobs.start("layer", lambda tell, stop: self.layer.enable() or self.layer.status()["state"])

    def layer_install(self, path=None):
        path = str(path or "").strip().strip('"') or None
        if path and not os.path.isfile(path):
            raise Say("没找到这个文件")
        return self.jobs.start("layer", lambda tell, stop: self.layer.install(path, tell, stop) or self.layer.status()["state"])

    def layer_remove(self):
        if self.jobs.busy():
            raise Say("上一件事还没做完，等它做完再来")
        self.layer.remove()
        return self.layer.status()
