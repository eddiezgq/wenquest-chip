# -*- coding: utf-8 -*-
"""照真跑的文件清单拼精简系统：清单里的文件、路上的每个链接，再加几个整目录（别的芯片可能用到清单外的文件）。
在工具镜像里跑（.github/workflows/layout-pack.yml）。漏了文件的话流程会直接停，判“未知”，不会假通过。"""

import glob
import os
import subprocess

seen = [x.strip() for x in open("/out/seen.txt")]
whole = ["/usr/local/lib/python3.12/dist-packages/librelane", "/foss/tools/klayout", "/foss/tools/magic", "/foss/tools/netgen", "/foss/tools/iverilog",
         "/foss/tools/yosys/share", "/foss/pdks/sky130A/libs.ref/sky130_fd_sc_hd", "/foss/pdks/sky130A/libs.tech/librelane", "/foss/pdks/sky130A/libs.tech/openlane",
         "/foss/pdks/sky130A/libs.tech/klayout", "/foss/pdks/sky130A/libs.tech/magic", "/foss/pdks/sky130A/libs.tech/netgen", "/usr/lib/python3.12", "/usr/share/tcltk",
         "/usr/local/lib/python3.12/dist-packages/klayout", "/usr/local/lib/python3.12/dist-packages/klayout.libs"]
seen += [os.path.realpath(p) for p in seen if "/../" in p or "/./" in p]
seen = [p for p in seen if "/../" not in p and "/./" not in p]
for w in whole:
    for d, _, fs in os.walk(os.path.realpath(w)):
        seen += [os.path.join(d, f) for f in fs]
    seen.append(w)
names = [p for p in seen if p.startswith("/usr/") and os.path.isfile(p)]
packages = set()
for i in range(0, len(names), 500):
    r = subprocess.run(["dpkg", "-S", *names[i : i + 500]], capture_output=True, text=True)
    packages |= {x.strip().split(":")[0] for ln in r.stdout.splitlines() for x in ln.split(": ")[0].split(",")}
open("/out/packages.txt", "w").write("\n".join(sorted(packages)) + "\n")
keep, todo = set(), list(seen)
done = set()
while todo:
    p = todo.pop()
    if p in done or not os.path.lexists(p):
        continue
    done.add(p)
    cur = "/"
    parts = [x for x in p.split("/") if x]
    for i, x in enumerate(parts):
        cur = os.path.join(cur, x)
        if os.path.islink(cur):
            keep.add(cur)
            to = os.path.normpath(os.path.join(os.path.dirname(cur), os.readlink(cur)))
            todo.append(os.path.join(to, *parts[i + 1:]))
            break
    else:
        if os.path.isfile(cur):
            keep.add(cur)
for p in packages:  # 用到的系统软件包，许可证一起带
    d = "/usr/share/doc/{}/copyright".format(p)
    if os.path.lexists(d):
        keep.add(d)
        if os.path.exists(d):
            keep.add(os.path.realpath(d))
for d in glob.glob("/foss/tools/*"):
    if any(k.startswith(os.path.realpath(d) + "/") for k in keep):  # 用到的工具，出处和许可证一起带
        for f in glob.glob(d + "/SOURCES*") + glob.glob(d + "/**/LICENSE*", recursive=True) + glob.glob(d + "/**/COPYING*", recursive=True):
            if os.path.isfile(f):
                keep.add(f)
open("/out/keep.txt", "w").write("\n".join(sorted(keep)) + "\n")
print(len(keep), sum(os.path.getsize(f) for f in keep if not os.path.islink(f)) >> 20, "MB")
