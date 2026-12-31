# 版图层里带了什么，按什么许可 / What the layout layer contains

我们没有改过这些程序，都是独立程序，由脚本用命令行调用。下面是上游源码地址；每样东西的确切版本（提交号）见同一文件夹的 `sources.txt`。
Nothing here was modified by us. Each is a separate program called from the command line. Exact versions are in `sources.txt` next to this file.

| 程序 Program | 许可证 Licence | 源码 Source |
| --- | --- | --- |
| Icarus Verilog | GPL-2.0-or-later | https://github.com/steveicarus/iverilog |
| GHDL | GPL-2.0-or-later | https://github.com/ghdl/ghdl |
| ghdl-yosys-plugin | GPL-3.0 | https://github.com/ghdl/ghdl-yosys-plugin |
| OpenSTA（在 OpenROAD 里 in OpenROAD） | GPL-3.0 | https://github.com/parallaxsw/OpenSTA |
| KLayout | GPL-3.0-or-later | https://github.com/KLayout/klayout |
| Netgen | GPL-1.0-or-later | https://github.com/RTimothyEdwards/netgen |
| Verilator | LGPL-3.0 或 or Artistic-2.0 | https://github.com/verilator/verilator |
| OpenROAD | BSD-3-Clause | https://github.com/The-OpenROAD-Project/OpenROAD |
| Yosys | ISC | https://github.com/YosysHQ/yosys |
| yosys-slang | ISC | https://github.com/povik/yosys-slang |
| Magic | 加州大学的宽松许可 permissive (UC Berkeley) | https://github.com/RTimothyEdwards/magic |
| LibreLane | Apache-2.0 | https://github.com/librelane/librelane |
| SKY130 工艺库 PDK, open_pdks | Apache-2.0 | https://github.com/google/skywater-pdk , https://github.com/RTimothyEdwards/open_pdks |
| IIC-OSIC-TOOLS（这些程序的编译来源 where the binaries come from） | Apache-2.0 | https://github.com/iic-jku/IIC-OSIC-TOOLS |
| Ubuntu 24.04 软件包 packages | 各自的许可 their own | `/usr/share/doc/<包名>/copyright`；源码 https://launchpad.net/ubuntu |

- `layout/render.py` 用了 KLayout 的 Python 库，这个脚本按 GPL-3.0-or-later 公开。
  `layout/render.py` uses the KLayout Python library and is released under GPL-3.0-or-later.
- 要 GPL 程序的源码：按 `sources.txt` 的提交号从上面的地址取；取不到就写信给我们（https://wenquestrobotics.com），我们提供，自你拿到这个包起三年有效。
  For the GPL sources, use the commit in `sources.txt` at the address above. If that fails, write to us and we will provide them, valid for three years from when you received this package.
