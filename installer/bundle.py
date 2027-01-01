# -*- coding: utf-8 -*-
"""把桌面版收成一个文件夹：python installer/bundle.py 输出文件夹 版本号 [--edition cn] [--layer layer.json]

只带跑起来要的：程序、版图脚本、三颗样板芯片（结果和图片）。Python、第三方库、Icarus Verilog 由 assemble.ps1 另放。
国内版不带 models_intl.py，AI 只剩 DeepSeek；收完把每个文件扫一遍，还有别家的名字就不出包。"""

import argparse
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAKE = ["wqchip", "layout", "designs"]
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", "package", "transistor", "*.sdc")
NOT_IN_CN = re.compile("claude|anthropic", re.I)
CN_EXAMPLES = os.path.join(ROOT, "installer", "examples-cn")  # DeepSeek 自己答的那几份


def scan(out):
    """每个文件的名字和内容都看"""
    raw, left = re.compile(NOT_IN_CN.pattern.encode(), re.I), []
    for d, _, fs in os.walk(out):
        for n in fs:
            with open(os.path.join(d, n), "rb") as f:
                if NOT_IN_CN.search(n) or raw.search(f.read()):
                    left.append(os.path.relpath(os.path.join(d, n), out))
    return sorted(left)


def make_cn(out):
    os.remove(os.path.join(out, "wqchip", "ai", "models_intl.py"))
    with open(os.path.join(out, "wqchip", "desktop", "EDITION"), "w", encoding="utf-8") as f:
        f.write("cn")
    ex = os.path.join(out, "wqchip", "desktop", "examples")
    for n in os.listdir(ex):
        src = os.path.join(CN_EXAMPLES, n)
        if not os.path.isfile(src):
            raise SystemExit("国内版缺例子 {}：要用 DeepSeek 重新录".format(n))
        shutil.copy2(src, os.path.join(ex, n))
    for lang in ("zh", "en"):  # 帮助里只讲国内用的模型
        shutil.copy2(os.path.join(ROOT, "installer", "help", "cn-{}.html".format(lang)), os.path.join(out, "wqchip", "desktop", "help-{}.html".format(lang)))
    left = scan(out)
    if left:
        raise SystemExit("国内版里还有不该有的字样：\n" + "\n".join(left))


def main(out, release, edition="intl", layer=None):
    if os.path.exists(out):
        raise SystemExit("{} 已经有了，先删掉".format(out))
    for p in TAKE:
        shutil.copytree(os.path.join(ROOT, p), os.path.join(out, p), ignore=SKIP)
    os.makedirs(os.path.join(out, "licenses"))
    shutil.copy2(os.path.join(ROOT, "layout", "package", "LICENSES.md"), os.path.join(out, "licenses", "layout-layer.md"))
    if layer:
        shutil.copy2(layer, os.path.join(out, "wqchip", "data", "layer.json"))
    with open(os.path.join(out, "RELEASE"), "w", encoding="utf-8") as f:
        f.write(release)
    if edition == "cn":
        make_cn(out)
    n = sum(len(fs) for _, _, fs in os.walk(out))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("{} 个文件，{:.1f} MB".format(n, size / 1e6))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("release")
    ap.add_argument("--edition", choices=["intl", "cn"], default="intl")
    ap.add_argument("--layer")
    a = ap.parse_args()
    main(a.out, a.release, a.edition, a.layer)
