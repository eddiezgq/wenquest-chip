# 问渠芯片 WenQuest Chip

写一段话，出一颗小的数字芯片：AI 选验过的功能块、填参数，程序生成代码、仿真、综合、出版图，再判“能不能流片”。

**现在做到**：X1，能给一颗芯片判“能不能流片”。还没有界面，也不能用一段话出芯片。计划见 `docs/plan.md`，进度见 `STATUS.md`。

| 目录 | 内容 |
|---|---|
| `wqchip/tools.py` | 找本机的工具（Yosys、Icarus Verilog），报版本 |
| `wqchip/synth.py` | 综合一遍，数出逻辑门和触发器 |
| `wqchip/schema/` | 设计描述 `design.yaml` 的读和校验，写法见 `docs/帮助/设计描述怎么写.md` |
| `wqchip/checks/` | 签核判定 19 项，纯函数（ADR-0007） |
| `wqchip/report.py` | 判定报告：`python -m wqchip.report designs/wq-encif` |
| `designs/wq-encif/` | 样板芯片：编码器接口。`rtl` 代码，`model` 参考模型，`tb` 逐拍仿真，`flow` 版图流程，`out` 结果 |
| `docs/` | 计划、实施细则、决策记录 |

```bash
pip install -r requirements-dev.txt     # 带 Yosys；Icarus Verilog 12 另装
python -m ruff check .
python -m pytest -q
python -m wqchip.synth designs/wq-encif/rtl/wq_encif.v wq_encif
python designs/wq-encif/tb/run.py       # 九组仿真，和参考模型逐拍比
```

版图要 Linux 和约 20 GB 的工具镜像，在 GitHub 上手动跑 `layout.yml`。

样板芯片是示例设计，没有流片，没有经过硅验证。
