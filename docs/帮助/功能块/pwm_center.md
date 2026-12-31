# 中心对齐 PWM（Centre-aligned PWM）

`type: pwm_center`

计数从 0 升到 top 再降回 0，一个来回是 2×top 拍。每对输出一上一下互补，切换之间两个都关，至少关 dead 拍（写 0 当 1）。占空比、周期、死区都在计数回到 0 时才换新值。kill 拉高后下一拍全部关断。

The count goes from 0 up to top and back, 2 x top clocks per period. Each pair is complementary, and both sides stay off for at least dead clocks at every change (0 counts as 1). Duty, period and dead time take new values only when the count is back at 0. When kill goes high every output is off on the next clock.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `pairs` | 1–3 | 3 | 几对输出 | Number of output pairs |
| `bits` | 6–12 | 10 | 分辨率位数 | Resolution in bits |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `en` | 输入 in | 1 | 使能 | Enable |
| `kill` | 输入 in | 1 | 强制关断 | Force everything off |
| `top` | 输入 in | 10 | 计数最大值 | Top of the count |
| `dead` | 输入 in | 8 | 死区，几拍 | Dead time in clocks |
| `duty` | 输入 in | 30 | 占空比，一对接一对，低位是第 0 对 | Duty values, pair 0 in the low bits |
| `hi` | 输出 out | 3 | 上管 | High side |
| `lo` | 输出 out | 3 | 下管 | Low side |
| `start` | 输出 out | 1 | 计数在 0，新一轮开始 | Count is 0, a new period starts |

## 怎么写 Example

```yaml
- id: my_block
  type: pwm_center
  params: {pairs: 3, bits: 10}
  ports: {en: …, kill: …, top: …, dead: …, duty: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 同一对的上管和下管绝不同时导通 The two sides of a pair are never on together
- 任何一次导通之前，两个都关够了死区 Before any side turns on, both have been off for the full dead time
- 死区计数和从外面数的关断时间对得上 The dead-time counter agrees with the off time counted from outside
- 要求关断的下一拍，全部关断 One clock after a stop request everything is off
- 占空比、周期、死区只在计数回到 0 时换 Duty, period and dead time change only at count 0
- 计数一次只走一步 The count moves by one step at a time
- 计数不超过 top The count never passes top

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 37，证明抓到 1，其余 2 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 37 were caught by simulation, 1 by proof, and 2 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 6665 µm²，最慢工况约能跑 129 MHz。

Estimate (SKY130, example parameters): about 6665 µm² of standard cells, about 129 MHz at the slowest corner.
