# -*- coding: utf-8 -*-
"""照真跑的文件清单拼精简系统：清单里的文件、路上的每个链接，再加几个整目录（别的芯片可能用到清单外的文件）。
在工具镜像里跑（.github/workflows/layout-pack.yml）。漏了文件的话流程会直接停，判“未知”，不会假通过。"""

import os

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
open("/out/keep.txt", "w").write("\n".join(sorted(keep)) + "\n")
print(len(keep), sum(os.path.getsize(f) for f in keep if not os.path.islink(f)) >> 20, "MB")
