# -*- coding: utf-8 -*-
"""给人看的话，中英各一份。程序里出错只抛中文，切到英文时照这张表换。测试保证桌面版自己抛的话一句不漏。"""

import functools
import re

from ..blocks import LIBRARY
from . import problems

TABLE = [
    (r"没有打开 WSL2：.*", "WSL2 was not turned on: the administrator prompt was declined, or this computer does not allow it"),
    (r"这一版还没有登记版图层的下载地址，请选本机的安装文件", "This version has no download address for the layout layer. Choose the file on this computer"),
    (r"停下了，下次接着下", "Stopped. The download will resume next time"),
    (r"下载断了，再点一次会接着下（(.*)）", r"The download was interrupted (\1). Press again to resume"),
    (r"缺版图层的清单", "The layout layer list is missing"),
    (r"安装文件和清单对不上，没有装。重新下载一次", "The file does not match the list and was not installed. Download it again"),
    (r"磁盘空间不够：要 (\d+) GB", r"Not enough disk space: \1 GB needed"),
    (r"停下了", "Stopped"),
    (r"没装上：(.*)", r"Installation failed: \1"),
    (r"装上了，但里面的版本不对", "Installed, but the version inside is wrong"),
    (r"先打开 WSL2", "Turn on WSL2 first"),
    (r"WSL2 打开了，重启电脑以后才能用", "WSL2 is on. Restart the computer before using it"),
    (r"WSL2 没装上，下载没成功。看看网络，再点一次；还不行，可能是下载服务器忙，过一小时再试",
     "WSL2 was not installed because the download failed. Check the network and press again. If it still fails, the download server may be busy; try in an hour"),
    (r"这台电脑的虚拟化没有打开。先重启一次；还不行，就到 BIOS 设置里打开虚拟化（见帮助）(.*)",
     r"Virtualization is off on this computer. Restart once; if that does not help, turn it on in the BIOS settings (see Help)\1"),
    (r"先装版图层", "Install the layout layer first"),
    (r"版图层旧了，先更新", "The layout layer is out of date. Update it first"),
    (r"这颗芯片的文件不全", "Files are missing from this chip"),
    (r"文件送不进版图层：(.*)", r"The files could not be sent to the layout layer: \1"),
    (r"磁盘满了，没有存下。腾出空间再来一次", "The disk is full, nothing was saved. Free some space and try again"),
    (r"没复制成，可能是磁盘满了。腾出空间再来一次", "Could not copy; the disk may be full. Free some space and try again"),
    (r"停下了，这次不算", "Stopped. This run does not count"),
    (r"超过 (\d+) 分钟还没跑完，停下了", r"Not finished after \1 minutes, stopped"),
    (r"流程中途停了，没有结果。看日志：(.*)", r"The flow stopped partway and gave no result. Log:\1"),
    (r"流程没走完，缺 (.*?)。看日志：(.*)", r"The flow did not finish; missing \1. Log:\2"),
    (r"出版图的时候设计被改过，这次不算，再跑一遍", "The design was changed during the run. It does not count; run it again"),
    (r"流程报错（退出码 (.*?)），这次不算。看日志：(.*)", r"The flow reported an error (exit code \1). This run does not count. Log:\2"),
    (r"上一件事还没做完，等它做完再来", "Something is still running. Wait for it to finish"),
    (r"没有这件事", "No such job"),
    (r"没有这份设计", "No such design"),
    (r"没有这颗芯片", "No such chip"),
    (r"先写一段需求", "Write what you need first"),
    (r"需求太长，最多 (\d+) 个字", r"Too long: at most \1 characters"),
    (r"还没填 AI 密钥", "No AI key yet"),
    (r"这份设计还没做好，不能确认", "This design is not ready and cannot be confirmed"),
    (r"要写明是谁确认的", "Write who is confirming"),
    (r"这份记录现在过不了检查，不能确认：(.*)", r"This design no longer passes the checks and cannot be confirmed: \1"),
    (r"目录 (.*) 不是空的，不覆盖", r"Folder \1 is not empty and will not be overwritten"),
    (r"写出来的芯片没过仿真或形式验证", "The chip did not pass simulation or formal proof"),
    (r"样板不能改，先复制一份", "Samples cannot be changed. Make a copy first"),
    (r"没有这家模型", "No such model"),
    (r"这不像一个密钥", "This does not look like a key"),
    (r"授权码不对或已到期，请重新粘贴", "The code is not valid or has expired. Paste it again"),
    (r"没有这张图", "No such picture"),
    (r"只能选中文或英文", "Choose Chinese or English"),
    (r"没找到这个文件", "File not found"),
    (r"没有这一页", "No such page"),
    (r"口令不对", "Wrong token"),
    (r"没有这个操作", "No such operation"),
    (r"先填授权码", "Enter the licence code first"),
    (r"内容太大", "Too large"),
    (r"请求不是 JSON 对象", "The request is not a JSON object"),
    (r"缺这一项：(.*)", r"Missing: \1"),
    (r"出错了：(.*)", r"Error: \1"),
    # 模型接口（wqchip/ai/models.py）
    (r"没有密钥：环境变量 (.*) 是空的", "No AI key yet"),
    (r"花到 (.*) 美元，再调一次可能超过上限 (.*) 美元，停下", r"Spent $\1. Another call could pass the limit of $\2, so it stopped"),
    (r"(\S+) 返回 401（密钥不对）", r"\1 refused the key"),
    (r"(\S+) 返回 402（余额不足）", r"\1: not enough balance"),
    (r"(\S+) 返回 429（太频繁或额度用完）", r"\1: too many requests or quota used up"),
    (r"(\S+) 返回 (\d+)", r"\1 answered \2"),
    (r"(\S+) 连不上（(.*)）。看看网络", r"Could not reach \1 (\2). Check the network"),
    # 进度
    (r"第 (\d+) 轮：全过了", r"Round \1: everything passed"),
    (r"第 (\d+) 轮：(\d+) 处要改", r"Round \1: \2 things to fix"),
    (r"第 (\d+) 轮：要问人", r"Round \1: questions for you"),
    (r"第 (\d+) 轮：做不了", r"Round \1: cannot be done"),
    (r"AI 在看需求、挑功能块", "The AI is reading the request and choosing blocks"),
    (r"重做一遍检查", "Running the checks again"),
    (r"准备", "Preparing"),
    (r"下载", "Downloading"),
    (r"核对", "Checking the file"),
    (r"安装", "Installing"),
]  # fmt: skip
TABLE = [(re.compile(a, re.S), b) for a, b in TABLE + problems.TABLE]
HAN = re.compile("[\u4e00-\u9fff]")


def en(text):
    """中文 → 英文；表里没有就原样。一句里套着的另一句也查表"""
    text = str(text)
    if not HAN.search(text):
        return text
    for pat, to in TABLE:
        m = pat.fullmatch(text)
        if m:
            return re.sub(r"(“?)\\(\d)", lambda k, m=m: k[1] + _inner(m.group(int(k[2])) or "", text, k[1]), to)
    if text in _proven():
        return _proven()[text]
    for cut, join in (("\n", "\n"), ("；", "; "), ("：", ": ")):  # 几句连着的；“哪里：怎么了”
        if cut in text:
            a, b = text.split(cut, 1)
            x, y = en(a), en(b)
            if (x, y) != (a, b):
                return x + join + y
    return text


def _inner(part, whole, quoted):
    """引号里的是用户或 AI 的原话，不动；只有功能块的性质有现成的英文"""
    if quoted:
        return _proven().get(part, part)
    part = en(part) if part != whole else part
    return part if HAN.search(part) else part.replace("、", ", ")


@functools.cache
def _proven():
    """功能块证明过的性质，块里本来就有中英两份"""
    return {v[0]: v[1] for cls in LIBRARY.values() for s in cls.SETS if cls.TYPE != "regfile" for v in cls(s).PROPS.values()}


def both(text):
    return {"zh": str(text), "en": en(text)}
