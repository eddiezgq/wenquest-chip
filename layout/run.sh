#!/bin/bash
# 一颗芯片出版图：综合 + 布局布线（LibreLane）+ 设计规则 / 电路一致 / 时序 + 密度 + 门级仿真 + 版图图片。
# 在 IIC-OSIC-TOOLS 镜像里跑（.github/workflows/layout.yml 调用）。用法：run.sh 仓库 设计名 结果目录（仓库只读）
set -u
REPO=$1; NAME=$2; OUT=$3
D=$REPO/designs/$NAME; L=$REPO/layout; P=${PDK_ROOT:-/foss/pdks}/sky130A
[ -f "$D/flow/config.json" ] || { echo "::error::没有这颗芯片：$NAME"; exit 1; }
W=$(mktemp -d)/$NAME
mkdir -p "$W" "$OUT/layout" "$OUT/reports"
cp -r "$D/rtl" "$D/flow" "$W/"
cd "$W/flow"
export PYTHONPATH=$REPO PYTHONDONTWRITEBYTECODE=1
python3 -c "import yaml" 2>/dev/null || pip install -q --user PyYAML==6.0.3
# 试跑：WQ_OVERRIDES 是一段 JSON，盖掉 config.json 里的几项
[ -n "${WQ_OVERRIDES:-}" ] && python3 -c 'import json,os; c=json.load(open("config.json")); c.update(json.loads(os.environ["WQ_OVERRIDES"])); json.dump(c,open("config.json","w"),indent=2); print(c)'
TOP=$(python3 -c 'import json; print(json.load(open("config.json"))["DESIGN_NAME"])')
MHZ=$(python3 -c 'import json; print(1000/json.load(open("config.json"))["CLOCK_PERIOD"])')
export WQ_LIBRELANE=$(librelane --version 2>&1 | grep -Eo "[0-9]+\.[0-9]+\.[0-9]+[A-Za-z0-9.+-]*" | head -1)
echo "$NAME  LibreLane: $WQ_LIBRELANE"
t0=$(date +%s)
R=$W/flow/runs/wq
FLOW="librelane --manual-pdk --pdk-root $(dirname "$P") --pdk sky130A --run-tag wq"
for n in 1 2 3 4; do  # 没收干净就对症换设置再跑，最多四次（ADR-0009）
  [ -f "$OUT/librelane.log" ] && mv "$OUT/librelane.log" "$OUT/librelane-$((n - 1)).log"
  rm -rf runs/wq
  $FLOW --overwrite --to Yosys.Synthesis config.json > "$OUT/librelane.log" 2>&1; rc=$?
  [ $rc = 0 ] || break
  # 综合完停一下，把推不动的弱单元换大一号，再接着布局布线
  python3 "$L/upsize.py" "$(ls runs/wq/*-yosys-synthesis/*.nl.v)" "$P/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v" config.json || exit 1
  $FLOW --from Checker.YosysUnmappedCells config.json >> "$OUT/librelane.log" 2>&1; rc=$?
  python3 "$L/retry.py" $n config.json "$R" "$OUT/layout/attempts.json"; [ $? = 10 ] || break
done
echo "LibreLane 退出码 $rc，用时 $(( $(date +%s) - t0 )) 秒"
tail -40 "$OUT/librelane.log"
[ -d "$R/final" ] || { echo "::error title=LibreLane 没有出最终结果::退出码 $rc"; exit 1; }
CHECK=""
[ -f "$D/out/layout/result.json" ] && [ "${WQ_CHECK:-1}" = 1 ] && CHECK="--check $D/out/layout/result.json"
python3 "$L/collect.py" "$R" "$OUT/layout" --clock-mhz "$MHZ" $CHECK; crc=$?
cp "$R"/final/gds/*.gds "$OUT/layout/$TOP.gds"
cp "$R"/final/nl/*.nl.v "$OUT/layout/$TOP.nl.v"
cp "$R"/final/def/*.def "$OUT/layout/$TOP.def" 2>/dev/null || true
cp "$R"/final/sdc/*.sdc "$OUT/layout/$TOP.sdc" 2>/dev/null || true
cp "$R"/final/metrics.json "$OUT/layout/metrics.json"
# 超限清单（哪些线、超多少），每个工况一份；出处留着，好查原因
for f in "$R"/*-openroad-stapostpnr/*/checks.rpt; do cp "$f" "$OUT/reports/$(basename "$(dirname "$f")").checks.rpt"; done
cp "$R"/resolved.json "$OUT/reports/" 2>/dev/null || true
python3 "$L/density.py" "$OUT/layout/$TOP.gds" "$TOP" "$P/libs.tech/klayout/drc/met_min_ca_density.lydrc" "$OUT/layout/density.json" || echo "::warning::密度没量出来"
python3 -m wqchip.simulate "$D" --netlist "$OUT/layout/$TOP.nl.v" --cells "$P/libs.ref/sky130_fd_sc_hd/verilog" --out "$OUT/gate"; grc=$?
LYP=$(ls "$P"/libs.tech/klayout/tech/*.lyp 2>/dev/null | head -1)
python3 -c "import klayout.lay" 2>/dev/null || pip install -q --user klayout > /dev/null 2>&1
python3 "$L/render.py" "$OUT/layout/$TOP.gds" "$LYP" "$OUT/layout" > /dev/null || { echo "::error::版图图片没出来"; crc=3; }
src=0
if [ "${WQ_TRANSISTOR:-1}" = 1 ] && [ -f "$D/flow/schmitt.py" ]; then  # 样板芯片另有一项：输入端施密特触发器的晶体管级仿真（ngspice）；桌面版不带 ngspice 的模型，不跑
  LIBSP=$(ls "$P"/libs.tech/combined/sky130.lib.spice "$P"/libs.tech/ngspice/sky130.lib.spice 2>/dev/null | head -1)
  mkdir -p "$OUT/transistor"
  python3 "$D/flow/schmitt.py" --lib "$LIBSP" --out "$OUT/transistor"; src=$?
fi
echo "rc=$rc collect=$crc schmitt=$src gate=$grc"
[ $grc = 0 ] && [ $rc = 0 ] && [ $crc = 0 ] && [ $src = 0 ]
