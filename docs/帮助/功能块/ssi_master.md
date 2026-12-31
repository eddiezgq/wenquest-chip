# SSI 主机（SSI master）

`type: ssi_master`

读绝对值编码器。平时时钟是高；启动后出正好 bits 个低高脉冲，每个高电平结束时收一位，高位在前；收完保持高电平 gap 拍，再给结果。格雷码编码器的读数会换成二进制。高低各 half 拍，写 0 当 1；半周期至少 4 拍，留给同步。

Reads an absolute encoder. The clock rests high; a start gives exactly the set number of low-high pulses and takes one bit at the end of each high, most significant bit first. The clock then rests for gap clocks before the result. Gray code is converted to binary. Low and high last half clocks each (0 counts as 1); use at least 4 to leave room for the synchroniser.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `bits` | 8–32 | 16 | 编码器位数 | Encoder bits |
| `code` | gray、binary | gray | 编码器输出：gray 格雷码，binary 二进制 | Encoder code: gray or binary |
| `time_bits` | 4–16 | 12 | 时间设定的位数 | Bits of the time settings |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `start` | 输入 in | 1 | 启动 | Start |
| `sdi` | 输入 in | 1 | 编码器来的数据 | Data from the encoder |
| `half` | 输入 in | 12 | 半周期几拍 | Half period |
| `gap` | 输入 in | 12 | 收完等几拍 | Rest after a reading |
| `sck` | 输出 out | 1 | 给编码器的时钟 | Clock to the encoder |
| `q` | 输出 out | 24 | 读数 | Reading |
| `valid` | 输出 out | 1 | 有新读数，出一拍 | New reading, one clock |
| `busy` | 输出 out | 1 | 正在读 | Reading |

## 怎么写 Example

```yaml
- id: my_block
  type: ssi_master
  params: {bits: 24, code: binary, time_bits: 12}
  ports: {start: …, sdi: …, half: …, gap: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 一次读数，时钟个数正好 One reading gives exactly the set number of clocks
- 不读的时候时钟保持高 The clock rests high
- 时钟低电平正好是设定的长度 Every low lasts exactly the set time
- 先收到的在高位，一位不错 The first bit is the top bit, and no bit is wrong
- 换出来的二进制再变回格雷码，和收到的一样 Turning the result back to Gray code gives what was received
- 没读完之前，旧结果不变 The old result stays until the reading ends
- 内部计数和从外面数的一样 Internal counters agree with the outside count

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 39，证明抓到 1，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 39 were caught by simulation, 1 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 5498 µm²，最慢工况约能跑 201 MHz。

Estimate (SKY130, example parameters): about 5498 µm² of standard cells, about 201 MHz at the slowest corner.
