# 正交解码（Quadrature decoder）

`type: quad_decode`

把编码器的 A、B 两相变成“走一步”和方向，A 超前 B 是正转；两相同时跳变报丢步，不计数。Z 相上升沿出一个脉冲。

Turns encoder phases A and B into step and direction (A leading B is forward). Both phases changing at once reports a lost step and does not count. The rising edge of Z gives one pulse.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `times` | 1、2、4 | 4 | 几倍频 | Edges counted per cycle |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `a` | 输入 in | 1 | A 相，已滤波 | Phase A, filtered |
| `b` | 输入 in | 1 | B 相，已滤波 | Phase B, filtered |
| `z` | 输入 in | 1 | Z 相，已滤波 | Index, filtered |
| `settled` | 输入 in | 1 | 滤波已稳定，复位后等它才开始 | Filter has settled; decoding starts after this |
| `en` | 输入 in | 1 | 计数使能 | Count enable |
| `inv` | 输入 in | 1 | 方向取反 | Invert direction |
| `clear_on_index` | 输入 in | 1 | Z 相脉冲时清零 | Clear on index |
| `step` | 输出 out | 1 | 走一步 | One step |
| `up` | 输出 out | 1 | 这一步是正转 | This step is forward |
| `lost` | 输出 out | 1 | 丢步：两相同时跳变 | Lost step: both phases changed |
| `index` | 输出 out | 1 | Z 相上升沿 | Rising edge of the index |
| `clear` | 输出 out | 1 | 该清零了 | Clear now |
| `dir` | 输出 out | 1 | 最近一步的方向，1 是正转 | Direction of the last step, 1 = forward |

## 怎么写 Example

```yaml
- id: my_block
  type: quad_decode
  params: {times: 2}
  ports: {a: …, b: …, z: …, settled: …, en: …, inv: …, clear_on_index: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 走一步，必定只有一相跳变 A step means exactly one phase changed
- 方向和相位走的方向一致 Direction matches the way the phase moved
- 两相同时跳必报丢步，而且不计数 Both phases at once always reports a lost step and never counts
- 两相都不动，不走步、不报错 No phase change, no step and no error
- 没使能时不走步、不报错 Disabled means no step and no error
- 该数的边沿一个不漏 No edge that should count is missed
- Z 相上升沿出且只出一个脉冲 One pulse, and only one, for each rising edge of Z
- 方向标志记住最近一步 dir remembers the last step
- 没对齐以前什么都不出 Nothing comes out before alignment

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 39，证明抓到 0，其余 1 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 39 were caught by simulation, 0 by proof, and 1 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 425 µm²，最慢工况约能跑 437 MHz。

Estimate (SKY130, example parameters): about 425 µm² of standard cells, about 437 MHz at the slowest corner.
