# -*- coding: utf-8 -*-
"""假的 wsl.exe：版图层的测试用。状态放在 FAKE_WSL 文件夹里；MODE 决定“出版图”这一步怎么表现。"""

import io
import os
import re
import shutil
import sys
import tarfile
import time

S = os.environ["FAKE_WSL"]
MODE = os.environ.get("FAKE_MODE", "good")
SRC = os.environ.get("FAKE_RESULT", "")
a = sys.argv[1:]
names = os.path.join(S, "names")
have = open(names).read().split() if os.path.exists(names) else ["Ubuntu"]


def save(v):
    with open(names, "w") as f:
        f.write("\n".join(v))


if MODE == "none":
    sys.exit(1)
if a[0] == "--version":
    print("2.6.1")
elif a[0] == "-l":
    print("\n".join(have))
elif a[0] == "--import":
    if MODE == "import_fails":
        print("虚拟化没有打开")
        sys.exit(1)
    save([*have, a[1]])
elif a[0] == "--unregister":
    save([x for x in have if x != a[1]])
elif a[0] == "--terminate":
    open(os.path.join(S, "stopped"), "w").close()
elif a[0] == "-d":
    cmd = a[5]
    if cmd == "cat /etc/wq-layer":
        print("t-1")
    elif "tar -xz" in cmd:
        if not os.path.exists(os.path.join(S, "stopped")):  # 没先停就送文件：旧的那一遍可能还在跑
            sys.exit("旧的还在跑")
        os.remove(os.path.join(S, "stopped"))
        shutil.rmtree(os.path.join(S, "job"), ignore_errors=True)
        with tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read())) as t:
            t.extractall(os.path.join(S, "job"), filter="data")
    elif "run.sh" in cmd:
        assert re.search(r"WQ_CHECK=0.*run\.sh /root/job/repo [a-z0-9_]+ /root/out", cmd)
        if MODE == "slow":
            for _ in range(300):
                time.sleep(0.1)
                if os.path.exists(os.path.join(S, "stopped")):
                    sys.exit(1)
        sys.exit(3 if MODE == "bad_exit" else 0)
    elif "tar -cz" in cmd:
        if MODE == "dead":
            sys.exit(2)
        with tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz") as t:
            t.add(os.path.join(SRC, "layout"), "layout", filter=lambda i: None if MODE == "half" and i.name.endswith("density.json") else i)
            t.add(os.path.join(SRC, "gate"), "gate")
    elif "grep" in cmd:
        print("Running 'Yosys.Synthesis'\nRunning 'OpenROAD.CTS'")
    elif "run.txt" in cmd:
        print("日志尾巴")
