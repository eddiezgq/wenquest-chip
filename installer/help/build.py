# -*- coding: utf-8 -*-
"""docs/帮助 里两篇中英对照的说明 → 中文、英文各一页网页帮助：python installer/help/build.py（要 pip install markdown）

图嵌在网页里，一种语言一个文件，放进 wqchip/desktop，点“帮助”就开，不联网。国内版另有一份，只写国内用的模型，打包时换上。

对照的写法只有四种，缺哪一种语言就报错，不会漏译：
  标题、表头、第一列、图说明：中文 / English
  表格：| … | 中文 | English |
  段落：一行中文，下一行 *English*
  列表：中文 *English*"""

import base64
import html
import os
import re

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DOCS, APP = os.path.join(ROOT, "docs", "帮助"), os.path.join(ROOT, "wqchip", "desktop")
PAGES = [("install", "问渠芯片桌面版.md"), ("request", "一段话出芯片.md")]
PAIR = re.compile(r"^(.*?)\s*(?<!\*)\*(?!\*)(.+)(?<!\*)\*(?!\*)$")
HAN = re.compile("[\u4e00-\u9fff]")
WORDS = {"zh": ("问渠芯片帮助", "问渠芯片", "目录"), "en": ("WenQuest Chip help", "WenQuest Chip", "Contents")}
# 国内版只讲国内用的模型。对不上就报错，不会悄悄漏
CN = {
    "zh": [("AI 要用你自己的密钥：在美国用 Claude，在中国用 DeepSeek。", "AI 要用你自己的 DeepSeek 密钥。"),
           ("我们用 `claude-sonnet-5-6` 实测，一次设计平均约 5 美分；", "花多少看需求长短；")],
    "en": [("The AI needs your own key: Claude in the US, DeepSeek in China.", "The AI needs your own DeepSeek key."),
           ("In our tests with `claude-sonnet-5-6`, a design cost about 5 US cents on average, and the software", "The cost depends on the length of the request. The software")],
}  # fmt: skip


def pick(text, lang, where):
    """“中文 / English” 取一种"""
    if " / " not in text:
        if HAN.search(text):
            raise SystemExit("缺英文：{}：{}".format(where, text))
        return text
    zh, en = text.split(" / ", 1)
    return zh if lang == "zh" else en


def one(text, lang, where):
    """把一篇对照的 markdown 变成一种语言的"""
    out, lines, i, code, head = [], text.split("\n"), 0, False, None
    while i < len(lines):
        s = lines[i]
        i += 1
        if s.startswith("```"):
            code = not code
        if code or s.startswith("```") or not s.strip():
            out.append(s)
            head = None if not s.strip() else head
            continue
        if s.startswith("|"):
            c = [x.strip() for x in s.strip("|").split("|")]
            if head is None:
                head = c
                if c[-2:] != ["中文", "English"]:
                    raise SystemExit("表头最后两列要是“中文 | English”：{}：{}".format(where, s))
                first = [pick(x, lang, where) for x in c[:-2]]
                out.append("| " + " | ".join([*first, "" if first else " "]) + " |")
            elif set(s) <= set("|- "):
                out.append("| " + " | ".join(["---"] * (len(c) - 1)) + " |")
            else:
                if len(c) != len(head) or not c[-1] or not c[-2]:
                    raise SystemExit("这一行缺一格：{}：{}".format(where, s))
                first = [pick(x, lang, where) for x in c[:-2]]
                out.append("| " + " | ".join([*first, c[-2 if lang == "zh" else -1]]) + " |")
            continue
        m = re.match(r"^(#+ |!\[)(.*?)(\]\(.*\))?$", s)
        if m:
            tail = (m[3] or "").replace("图/zh-", "图/" + lang + "-")
            out.append(m[1] + pick(m[2], lang, where) + tail)
            continue
        m = re.match(r"^(> |- |\d+\. )?(.*)$", s)
        lead, body = m[1] or "", m[2]
        p = PAIR.match(body)
        if p and p[1]:
            zh, en = p[1], p[2]
        elif not p and i < len(lines) and (q := PAIR.match(lines[i].removeprefix(lead))) and not q[1]:
            zh, en = body, q[2]
            i += 1
        else:
            raise SystemExit("这一段不是中英成对的：{}：{}".format(where, s))
        out.append(lead + (zh if lang == "zh" else en))
    return "\n".join(out)


with open(os.path.join(HERE, "style.css"), encoding="utf-8") as _f:
    CSS = _f.read()


def picture(m, lang):
    with open(os.path.join(DOCS, "图", os.path.basename(m[2])), "rb") as f:
        src = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    return '<figure><img src="{}" alt="{}"><figcaption>{}</figcaption></figure>'.format(src, m[1], m[1])


def page(lang, cn=False):
    title, brand, contents = WORDS[lang]
    nav, body, used = [], [], set()
    for key, name in PAGES:
        with open(os.path.join(DOCS, name), encoding="utf-8") as f:
            md = one(f.read(), lang, name)
        for a, b in CN[lang] if cn else ():
            used |= {a} if a in md else set()
            md = md.replace(a, b)
        nav.append('<li><a href="#{}">{}</a></li>'.format(key, html.escape(re.match(r"# (.*)", md)[1])))
        h = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
        h = re.sub(r'<p><img alt="(.*?)" src="(.*?)" ?/?></p>', lambda m: picture(m, lang), h)
        h = re.sub(r"<thead>.*?</thead>", "", h, flags=re.S)
        h = re.sub(r"<table>(?=\s*<tbody>\s*<tr>\s*<td>\d+</td>)", '<table class="num">', h)
        body.append('<section id="{}">\n{}\n</section>'.format(key, h))
    if cn and len(used) != len(CN[lang]):
        raise SystemExit("国内版要换的这几句找不到了：{}".format([a for a, _ in CN[lang] if a not in used]))
    return """<!doctype html>
<html lang="{}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{}</title><link rel="icon" href="data:,"><style>{}</style></head><body><div class="page">
<aside><b>{}</b><nav aria-label="{}"><ul>{}</ul></nav></aside>
<main>{}</main></div></body></html>
""".format("zh-CN" if lang == "zh" else "en", title, CSS, brand, contents, "".join(nav), "\n".join(body))


def files():
    """→ {路径: 内容}"""
    out = {}
    for lang in ("zh", "en"):
        out[os.path.join(APP, "help-{}.html".format(lang))] = page(lang)
        out[os.path.join(HERE, "cn-{}.html".format(lang))] = page(lang, cn=True)
    return out


if __name__ == "__main__":
    for path, text in files().items():
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(os.path.relpath(path, ROOT), "{:.0f} KB".format(len(text) / 1024))
