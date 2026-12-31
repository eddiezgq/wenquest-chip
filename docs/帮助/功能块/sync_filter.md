# 同步与滤波（Synchroniser and glitch filter）

`type: sync_filter`

外面来的信号先过两级同步，再滤毛刺：和现在的输出不同，而且连续 len+1 拍都不同，输出才跟过去。

Two synchroniser stages, then a glitch filter: the output follows only after len+1 clocks in a row that differ.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `ways` | 1–8 | 1 | 几路信号 | Number of signals |
| `len_bits` | 1–8 | 4 | 滤波长度的位数，8 位最长 256 拍 | Bits of the filter length, 8 bits = up to 256 clocks |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `d` | 输入 in | 3 | 外面来的信号 | Raw inputs |
| `len` | 输入 in | 4 | 滤波长度 | Filter length |
| `q` | 输出 out | 3 | 滤波后的信号 | Filtered outputs |
| `settled` | 输出 out | 1 | 输出已和输入一致 | Outputs agree with the inputs |

## 怎么写 Example

```yaml
- id: my_block
  type: sync_filter
  params: {ways: 3, len_bits: 4}
  ports: {d: …, len: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 同步正好晚两拍 The synchroniser is exactly two clocks late
- 短于设定的毛刺绝不通过 A pulse shorter than the setting never gets through
- 够长的变化一定跟过去 A change that lasts long enough is followed
- 稳定标志只在全部跟上时有效 settled is high only when every output has caught up
- 内部计数和从外面数的一样 The internal count equals the count seen from outside

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 40，证明抓到 0，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 40 were caught by simulation, 0 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 1316 µm²，最慢工况约能跑 422 MHz。

Estimate (SKY130, example parameters): about 1316 µm² of standard cells, about 422 MHz at the slowest corner.
