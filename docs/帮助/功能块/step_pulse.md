# 步进脉冲（Step pulse generator）

`type: step_pulse`

给一次启动，发出指定个数的脉冲：先摆好方向，等 setup 拍，再一个接一个地高 high 拍、低 low 拍（写 0 当 1）。中途叫停，发完手上这一个再停。

One start sends the given number of pulses: direction first, then setup clocks, then high for high clocks and low for low clocks each (0 counts as 1). A stop request ends the run after the current pulse.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `count_bits` | 4–24 | 16 | 脉冲个数的位数 | Bits of the pulse count |
| `time_bits` | 4–20 | 16 | 时间设定的位数 | Bits of the time settings |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `start` | 输入 in | 1 | 启动 | Start |
| `stop` | 输入 in | 1 | 叫停 | Stop |
| `dir_in` | 输入 in | 1 | 方向 | Direction |
| `count` | 输入 in | 16 | 发几个脉冲 | Number of pulses |
| `setup` | 输入 in | 16 | 方向提前几拍 | Direction setup time |
| `high` | 输入 in | 16 | 高电平几拍 | High time |
| `low` | 输入 in | 16 | 低电平几拍 | Low time |
| `step` | 输出 out | 1 | 脉冲 | Step pulse |
| `dir` | 输出 out | 1 | 方向 | Direction |
| `busy` | 输出 out | 1 | 正在发 | Running |
| `done` | 输出 out | 1 | 发完或停下，出一拍 | Finished or stopped, one clock |
| `left` | 输出 out | 16 | 还剩几个 | Pulses left |

## 怎么写 Example

```yaml
- id: my_block
  type: step_pulse
  params: {count_bits: 16, time_bits: 16}
  ports: {start: …, stop: …, dir_in: …, count: …, setup: …, high: …, low: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 没人叫停，发出的脉冲正好是指定的个数 Without a stop, exactly the requested number of pulses is sent
- 已发的加剩下的等于总数 Sent plus remaining equals the total
- 每个脉冲的高电平正好是设定的长度 Every pulse is high for exactly the set time
- 两个脉冲之间的低电平正好是设定的长度 The low time between pulses is exactly as set
- 方向摆好以后，等够 setup 拍才发第一个脉冲 The first pulse waits the full setup time after direction is set
- 运行中方向不变 Direction never changes during a run
- 空闲时不出脉冲 No pulses while idle
- 内部倒计时和从外面数的一样 The internal timer agrees with time counted from outside

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 37，证明抓到 1，其余 2 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 37 were caught by simulation, 1 by proof, and 2 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 5559 µm²，最慢工况约能跑 161 MHz。

Estimate (SKY130, example parameters): about 5559 µm² of standard cells, about 161 MHz at the slowest corner.
