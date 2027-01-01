# 问渠芯片 WenQuest Chip

写一段话，出一颗小的数字芯片：AI 选验过的功能块、填参数，程序生成代码、仿真、综合、出版图，再判“能不能流片”。

**现在做到**：X3。在 `design.yaml` 里写用哪几块、怎么连，就能出整颗芯片的代码、仿真、形式验证、版图和判定。写一段话也能出芯片，真模型考试 24 遍全对（`docs/考试/`）；还没有界面。计划见 `docs/plan.md`，进度见 `STATUS.md`。

| 目录 | 内容 |
|---|---|
| `wqchip/blocks/` | 功能块库，16 种。手册：`docs/帮助/功能块/` |
| `wqchip/chip.py` | 连起来 → 整颗芯片的代码和参考模型；连线有错当场拦下 |
| `wqchip/simulate.py`、`verify.py` | 逐拍仿真、形式验证 |
| `wqchip/checks/`、`report.py` | 签核判定 19 项（纯函数，ADR-0007）和报告 |
| `wqchip/qualify.py` | 功能块入库检查：三组参数、随机仿真、证明、自动改坏 |
| `wqchip/estimate.py` | 面积、速度估算 |
| `layout/` | 版图流程，在 GitHub 上手动跑 `layout.yml` |
| `designs/` | 三颗样板芯片：编码器接口、三相 PWM、传感器串口 |
| `docs/` | 计划、实施细则、决策记录 |

```bash
pip install -r requirements-dev.txt     # 带 Yosys；Icarus Verilog 12 另装
python -m ruff check .
python -m pytest -q
python -m wqchip.chip designs/wq-pwm3       # 由描述生成代码
python -m wqchip.simulate designs/wq-pwm3   # 仿真
python -m wqchip.verify designs/wq-pwm3     # 形式验证
python -m wqchip.report designs/wq-pwm3     # 判定
```

版图要 Linux 和约 20 GB 的工具镜像，在 GitHub 上手动跑 `layout.yml`。

三颗样板芯片都是示例设计，没有流片，没有经过硅验证。
