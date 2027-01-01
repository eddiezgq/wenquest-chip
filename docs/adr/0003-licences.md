# ADR-0003 工具按许可证分开用

- 状态：已接受（Eddie 2026-12-30 17:07“按建议”）
- 背景：12-30 逐个读了许可证原文（各项目主分支）。

## 决定
| 工具 | 许可证 | 怎么用 |
| --- | --- | --- |
| Yosys、SBY | ISC | 随安装包带 |
| OpenROAD | BSD 3 条款 | 版图层里 |
| LibreLane、SKY130 工艺库、open_pdks、IIC-OSIC-TOOLS 镜像 | Apache 2.0 | 版图层里 |
| Magic | 加州大学的宽松许可 | 版图层里 |
| Icarus Verilog | GPL 2 | 独立程序，命令行调；随包附许可证和源码出处 |
| OpenSTA、KLayout | GPL 3 | 同上 |
| Netgen | GPL 1 | 同上 |
| GHDL、ghdl-yosys-plugin | GPL 2、GPL 3 | 同上（X4 按实际清单补：Yosys 启动时会带上它们） |
| Verilator | LGPL 3 或 Artistic 2.0 | 版图层里 |

我们的程序不链接、不导入 GPL 的代码，只读写文件、调命令行。

## 后果
镜像里还有别的小工具，X4 打安装包以前按实际带的清单再核对一遍。`flow/render.py` 用了 KLayout 的 Python 库，只在版图容器里单独跑，X4 定为随它按 GPL 公开。`flow/render.py` 现在是 `layout/render.py`。
