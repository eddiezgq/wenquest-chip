# 拆字节发送（Byte sender）

`type: byte_send`

把一个宽数据拆成一帧字节，一个个交给串口：帧头、数据（高字节在前）、校验和（数据各字节相加，取低 8 位）。串口缓冲满了就等；一帧没交完又来新数据，新的不要，报 missed。

Splits a wide value into a frame of bytes for the UART: header, data (high byte first), checksum (low 8 bits of the sum of the data bytes). It waits while the UART buffer is full. New data that arrives before a frame is handed over is dropped and reported as missed.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `bytes` | 1–8 | 2 | 数据几个字节 | Data bytes |
| `head` | 0–255 | 165 | 帧头 | Header byte |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `load` | 输入 in | 1 | 有新数据 | New data |
| `word` | 输入 in | 24 | 数据 | Data |
| `full` | 输入 in | 1 | 串口缓冲满 | UART buffer full |
| `data` | 输出 out | 8 | 这个字节 | Byte |
| `we` | 输出 out | 1 | 交给串口 | Hand over to the UART |
| `busy` | 输出 out | 1 | 这一帧还没交完 | Frame not finished |
| `missed` | 输出 out | 1 | 丢了一个新数据，出一拍 | New data dropped, one clock |

## 怎么写 Example

```yaml
- id: my_block
  type: byte_send
  params: {bytes: 3, head: 165}
  ports: {load: …, word: …, full: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 交出去的字节，次序和内容都对 Every byte handed over is the right one in the right order
- 校验和对 The checksum is right
- 串口满了就原地等，不丢字节 It waits while the UART is full and loses nothing
- 一帧的字节数正好 A frame has exactly the right number of bytes
- 没交完又来的，不要并报告 New data during a frame is dropped and reported
- 没事不出字节 No bytes without data
- 剩下没交的就是数据的后半截 What is left is the rest of the data

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 39，证明抓到 1，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 39 were caught by simulation, 1 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 2700 µm²，最慢工况约能跑 190 MHz。

Estimate (SKY130, example parameters): about 2700 µm² of standard cells, about 190 MHz at the slowest corner.
