# 捕获与测频（Period capture）

`type: capture`

量两个上升沿之间隔了几拍。隔得太久、计时器装不下，就报 late，不给数；所以给出来的周期一定是对的。脉冲停了不会马上报：要等下一个沿来了才知道，在那以前 period 一直是旧值。频率 = 时钟频率 ÷ 周期。

Measures the clocks between two rising edges. If the gap is too long for the timer it reports late and gives no number, so a period that is given is always right. When the pulses stop nothing is reported until the next edge arrives; period keeps its old value. Frequency = clock frequency / period.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `bits` | 4–32 | 24 | 计时器位数 | Timer width |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `sig` | 输入 in | 1 | 要量的信号，已滤波 | Signal to measure, filtered |
| `en` | 输入 in | 1 | 使能 | Enable |
| `period` | 输出 out | 24 | 周期，几拍 | Period in clocks |
| `valid` | 输出 out | 1 | 有新结果，出一拍 | New result, one clock |
| `late` | 输出 out | 1 | 隔得太久，出一拍 | Gap too long, one clock |

## 怎么写 Example

```yaml
- id: my_block
  type: capture
  params: {bits: 24}
  ports: {sig: …, en: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 给出来的周期和从外面数的一样 A period that is given equals the gap counted from outside
- 装不下的绝不给数，必报 late A gap too long for the timer never gives a number and always reports late
- 第二个沿起，每个沿都有交代 From the second edge on, every edge gets an answer
- 没有新结果时，旧结果不变 The old result stays until a new one comes
- 内部计时和从外面数的一样 The internal timer agrees with the outside count

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 29，证明抓到 10，其余 1 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 29 were caught by simulation, 10 by proof, and 1 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 3309 µm²，最慢工况约能跑 141 MHz。

Estimate (SKY130, example parameters): about 3309 µm² of standard cells, about 141 MHz at the slowest corner.
