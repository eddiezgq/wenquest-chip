# 复位与时钟节拍（Reset and clock tick）

`type: clk_reset`

复位引脚一拉低，内部马上复位；放开以后等几拍，跟着时钟沿一起放开。用了这一块，别的块的复位自动改用它放出来的。另外每 div 拍出一个节拍。

Internal reset starts at once when the pin goes low and ends on a clock edge a few clocks after the pin is released. When this block is present, every other block uses its reset automatically. It also gives one tick every div clocks.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `stages` | 2–3 | 2 | 放开复位要等几级 | Release stages |
| `div` | 1–16777216 | 50 | 几拍出一个节拍 | Clocks per tick |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `rst_out` | 输出 out | 1 | 给别的块用的复位，低有效 | Reset for the other blocks, active low |
| `tick` | 输出 out | 1 | 节拍 | Tick |

## 怎么写 Example

```yaml
- id: my_block
  type: clk_reset
  params: {stages: 2, div: 12}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 引脚一复位，内部马上复位 Internal reset follows the pin at once
- 放开以后正好等设定的级数 Release comes exactly the set number of clocks later
- 正好每 div 拍一个节拍 Exactly one tick every div clocks

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 30，证明抓到 4，其余 6 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 30 were caught by simulation, 4 by proof, and 6 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 324 µm²，最慢工况约能跑 968 MHz。

Estimate (SKY130, example parameters): about 324 µm² of standard cells, about 968 MHz at the slowest corner.
